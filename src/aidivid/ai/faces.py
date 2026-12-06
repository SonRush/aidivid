"""Detección de rostros con YuNet (F-21): sigue al sujeto principal para el reencuadre vertical.

Usa `onnxruntime` y un `ffmpeg` inyectado que entrega fotogramas BGR 640x640 (con bandas abajo o a
la derecha para conservar la proporción). El modelo (`face_detection_yunet_2023mar.onnx`, MIT)
debe estar ya descargado; aquí no se usa la red.
"""

from __future__ import annotations

import subprocess  # nosec B404 - ffmpeg conocido, lista fija, sin shell
from collections.abc import Sequence
from pathlib import Path

import numpy as np

from aidivid.ai.providers import AIUnavailableError
from aidivid.ai.reframe import Detection

SIZE = 640
STRIDES = (8, 16, 32)
MIN_SCORE = 0.6
NMS_IOU = 0.3
MAX_SAMPLES = 1800  # tope de fotogramas analizados por llamada


def decode(outputs: Sequence[np.ndarray]) -> list[tuple[float, float, float, float, float]]:
    """Salidas de YuNet → rostros (x, y, ancho, alto, puntuación) en píxeles de 640x640."""
    cls, obj, box = outputs[0:3], outputs[3:6], outputs[6:9]
    found: list[tuple[float, float, float, float, float]] = []
    for i, stride in enumerate(STRIDES):
        cols = SIZE // stride
        score = np.sqrt(np.clip(cls[i][0, :, 0], 0, 1) * np.clip(obj[i][0, :, 0], 0, 1))
        for idx in np.nonzero(score >= MIN_SCORE)[0]:
            row, col = divmod(int(idx), cols)
            b = box[i][0, idx]
            cx, cy = (col + b[0]) * stride, (row + b[1]) * stride
            w, h = float(np.exp(b[2])) * stride, float(np.exp(b[3])) * stride
            found.append((cx - w / 2, cy - h / 2, w, h, float(score[idx])))
    return nms(found)


def nms(
    faces: list[tuple[float, float, float, float, float]],
) -> list[tuple[float, float, float, float, float]]:
    kept: list[tuple[float, float, float, float, float]] = []
    for f in sorted(faces, key=lambda f: -f[4]):
        if all(_iou(f, k) < NMS_IOU for k in kept):
            kept.append(f)
    return kept


def _iou(a: tuple[float, ...], b: tuple[float, ...]) -> float:
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2, y2 = min(a[0] + a[2], b[0] + b[2]), min(a[1] + a[3], b[1] + b[3])
    inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    union = a[2] * a[3] + b[2] * b[3] - inter
    return inter / union if union > 0 else 0.0


def main_face(faces: list[tuple[float, float, float, float, float]]) -> int | None:
    """Índice del sujeto principal: el rostro más grande (área por puntuación)."""
    if not faces:
        return None
    return max(range(len(faces)), key=lambda i: faces[i][2] * faces[i][3] * faces[i][4])


class FaceTracker:
    def __init__(self, ffmpeg: str, model: Path) -> None:
        try:
            import onnxruntime  # noqa: PLC0415
        except ImportError as exc:
            raise AIUnavailableError("falta onnxruntime: instala el extra 'ai'") from exc
        if not model.is_file():
            raise AIUnavailableError("el modelo YuNet no está instalado")
        self._ffmpeg = ffmpeg
        self._session = onnxruntime.InferenceSession(str(model), providers=["CPUExecutionProvider"])

    def track(self, path: str, width: int, height: int, every_s: float = 0.5) -> list[Detection]:
        """Centro horizontal (0..1) del rostro principal cada `every_s` segundos."""
        if width <= 0 or height <= 0:
            raise AIUnavailableError("el medio no tiene dimensiones de video")
        content_w = min(SIZE, SIZE * width / height)  # ancho útil dentro del lienzo 640x640
        vf = (
            f"fps=1/{every_s},scale={SIZE}:{SIZE}:force_original_aspect_ratio=decrease,"
            f"pad={SIZE}:{SIZE}:0:0:black"
        )
        cmd = [self._ffmpeg, "-v", "error", "-i", path, "-an", "-vf", vf, "-frames:v",
               str(MAX_SAMPLES), "-f", "rawvideo", "-pix_fmt", "bgr24", "-"]  # fmt: skip
        try:
            done = subprocess.run(  # noqa: S603  # nosec B603 - lista fija, sin shell
                cmd, capture_output=True, timeout=600, check=False
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise AIUnavailableError("no se pudo ejecutar ffmpeg") from exc
        if done.returncode != 0:
            raise AIUnavailableError("ffmpeg no pudo leer el video")
        size = SIZE * SIZE * 3
        out: list[Detection] = []
        for n in range(len(done.stdout) // size):
            raw = done.stdout[n * size : (n + 1) * size]
            frame = np.frombuffer(raw, dtype=np.uint8).reshape(SIZE, SIZE, 3)
            tensor = np.ascontiguousarray(frame.transpose(2, 0, 1)[None], dtype=np.float32)
            faces = decode(self._session.run(None, {"input": tensor}))
            pick = main_face(faces)
            if pick is not None:
                x, _, w, _, _ = faces[pick]
                cx = float(min(max((x + w / 2) / content_w, 0.0), 1.0))
                out.append(Detection(n * every_s, cx))
        return out
