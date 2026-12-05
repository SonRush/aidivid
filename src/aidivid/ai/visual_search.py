"""Búsqueda visual por texto con CLIP local (F-17): «encuentra el plano donde sale X».

Extrae un fotograma cada `every_s` segundos con un `ffmpeg` inyectado, calcula sus vectores con
OpenCLIP (modelo ya descargado, extra `vision`) y ordena por similitud con el texto. Todo se
queda en el equipo; el resultado son tiempos candidatos que la persona revisa.
"""

from __future__ import annotations

import subprocess  # nosec B404 - ffmpeg conocido, lista fija, sin shell
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from aidivid.ai.providers import AIUnavailableError

SIZE = 224
MAX_FRAMES = 600
MAX_QUERY_CHARS = 200
_MEAN = np.array([0.48145466, 0.4578275, 0.40821073], dtype=np.float32)
_STD = np.array([0.26862954, 0.26130258, 0.27577711], dtype=np.float32)


@dataclass(frozen=True)
class Hit:
    seconds: float
    score: float


@dataclass(frozen=True)
class VisualIndex:
    seconds: tuple[float, ...]
    vectors: Any  # matriz (N, D) normalizada


def frames_to_tensor(raw: bytes, count: int) -> np.ndarray:
    """Bytes RGB (count, 224, 224, 3) → tensor NCHW normalizado como CLIP."""
    if count < 1 or len(raw) != count * SIZE * SIZE * 3:
        raise AIUnavailableError("fotogramas inesperados")
    img = np.frombuffer(raw, dtype=np.uint8).reshape(count, SIZE, SIZE, 3).astype(np.float32)
    img = (img / 255.0 - _MEAN) / _STD
    return np.ascontiguousarray(img.transpose(0, 3, 1, 2), dtype=np.float32)


class ClipSearcher:
    def __init__(self, ffmpeg: str, model_file: Path, arch: str = "ViT-B-32") -> None:
        try:
            import open_clip  # noqa: PLC0415
            import torch  # noqa: PLC0415
        except ImportError as exc:
            raise AIUnavailableError("falta el extra opcional 'vision' (torch, open_clip)") from exc
        if not model_file.is_file():
            raise AIUnavailableError("el modelo CLIP no está instalado")
        self._ffmpeg, self._torch = ffmpeg, torch
        model, _train, _val = open_clip.create_model_and_transforms(
            arch, pretrained=str(model_file), device="cpu"
        )
        self._model = model.eval()
        self._tokenizer = open_clip.get_tokenizer(arch)

    def _embed_frames(self, tensor: np.ndarray) -> Any:
        with self._torch.no_grad():
            vec = self._model.encode_image(self._torch.from_numpy(tensor))
            return (vec / vec.norm(dim=-1, keepdim=True)).numpy()

    def index_video(self, path: Path, every_s: float = 2.0) -> VisualIndex:
        if not 0.1 <= every_s <= 3600:
            raise AIUnavailableError("intervalo fuera de rango")
        args = [
            self._ffmpeg, "-hide_banner", "-v", "error", "-nostdin", "-i", str(path),
            "-vf", f"fps=1/{every_s},scale={SIZE}:{SIZE}:force_original_aspect_ratio=increase,"
            f"crop={SIZE}:{SIZE}", "-frames:v", str(MAX_FRAMES), "-f", "rawvideo",
            "-pix_fmt", "rgb24", "-",
        ]  # fmt: skip
        try:
            done = subprocess.run(  # noqa: S603  # nosec B603 - lista fija, sin shell
                args, capture_output=True, timeout=600, check=False
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise AIUnavailableError("no se pudo ejecutar ffmpeg") from exc
        frame = SIZE * SIZE * 3
        count = len(done.stdout) // frame
        if done.returncode != 0 or count == 0:
            raise AIUnavailableError("no se pudieron extraer fotogramas")
        tensor = frames_to_tensor(done.stdout[: count * frame], count)
        vectors = np.concatenate(
            [self._embed_frames(tensor[i : i + 16]) for i in range(0, count, 16)]
        )
        return VisualIndex(tuple(i * every_s for i in range(count)), vectors)

    def search(self, query: str, index: VisualIndex, k: int = 5) -> list[Hit]:
        text = query.strip()
        if not text or len(text) > MAX_QUERY_CHARS:
            raise AIUnavailableError(f"la búsqueda debe tener entre 1 y {MAX_QUERY_CHARS} letras")
        with self._torch.no_grad():
            vec = self._model.encode_text(self._tokenizer([text]))
            vec = (vec / vec.norm(dim=-1, keepdim=True)).numpy()[0]
        scores = index.vectors @ vec
        order = np.argsort(-scores)[: max(1, k)]
        return [Hit(index.seconds[int(i)], float(scores[int(i)])) for i in order]
