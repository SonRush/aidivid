"""Quitar fondo de una imagen con U²-Net local (F-19), sin red ni dependencias nuevas.

Usa `onnxruntime` (extra `ai`) y un `ffmpeg` inyectado para decodificar y reescalar; el modelo
(`u2net.onnx`) debe estar ya descargado. Salida: PNG con canal alfa. Para vídeo, extrae los
fotogramas con ffmpeg y llama a esta función por imagen (futuro).
"""

from __future__ import annotations

import subprocess  # nosec B404 - ffmpeg conocido, lista fija, sin shell
from pathlib import Path

import numpy as np

from aidivid.ai.providers import AIUnavailableError

SIZE = 320
_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)


def _run(args: list[str], stdin: bytes | None = None, timeout: float = 120.0) -> bytes:
    try:
        done = subprocess.run(  # noqa: S603  # nosec B603 - lista fija, sin shell, con tiempo máximo
            args, input=stdin, capture_output=True, timeout=timeout, check=False
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise AIUnavailableError("no se pudo ejecutar ffmpeg") from exc
    if done.returncode != 0:
        raise AIUnavailableError("ffmpeg no pudo procesar la imagen")
    return done.stdout


def preprocess(rgb: bytes) -> np.ndarray:
    """RGB 320x320 → tensor NCHW normalizado."""
    if len(rgb) != SIZE * SIZE * 3:
        raise AIUnavailableError("tamaño de imagen inesperado")
    img = np.frombuffer(rgb, dtype=np.uint8).reshape(SIZE, SIZE, 3).astype(np.float32) / 255.0
    img = (img - _MEAN) / _STD
    return np.ascontiguousarray(img.transpose(2, 0, 1)[None], dtype=np.float32)


def postprocess(output: np.ndarray) -> bytes:
    """Mapa de salida → máscara de 8 bits normalizada a 0..255."""
    mask = np.squeeze(output).astype(np.float32)
    low, high = float(mask.min()), float(mask.max())
    mask = (mask - low) / (high - low) if high > low else np.zeros_like(mask)
    return bytes((mask * 255.0).clip(0, 255).astype(np.uint8).tobytes())


class BackgroundRemover:
    def __init__(self, ffmpeg: str, model: Path) -> None:
        try:
            import onnxruntime  # noqa: PLC0415
        except ImportError as exc:
            raise AIUnavailableError("falta onnxruntime: instala el extra 'ai'") from exc
        if not model.is_file():
            raise AIUnavailableError("el modelo U²-Net no está instalado")
        self._ffmpeg = ffmpeg
        self._session = onnxruntime.InferenceSession(str(model), providers=["CPUExecutionProvider"])

    def remove(self, source: Path, output: Path) -> Path:
        """Escribe `output` (PNG con transparencia) con el sujeto principal de `source`."""
        if output.suffix.lower() != ".png":
            raise AIUnavailableError("el destino debe ser .png")
        base = [self._ffmpeg, "-hide_banner", "-v", "error", "-nostdin"]
        rgb = _run(
            [*base, "-i", str(source), "-frames:v", "1", "-vf", f"scale={SIZE}:{SIZE}",
             "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
        )  # fmt: skip
        name = self._session.get_inputs()[0].name
        mask = postprocess(self._session.run(None, {name: preprocess(rgb)})[0])
        mask_file = output.with_suffix(".mask.gray")
        mask_file.write_bytes(mask)
        try:
            _run(
                [*base, "-y", "-i", str(source), "-f", "rawvideo", "-pix_fmt", "gray",
                 "-s", f"{SIZE}x{SIZE}", "-i", str(mask_file), "-filter_complex",
                 "[1:v][0:v]scale2ref[m][v];[v]format=rgba[c];[c][m]alphamerge",
                 "-frames:v", "1", str(output)]
            )  # fmt: skip
        finally:
            mask_file.unlink(missing_ok=True)
        return output
