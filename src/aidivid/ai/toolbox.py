"""Conjunto de herramientas de IA locales cargadas desde una carpeta de modelos (sin red).

Cada pieza es opcional: si falta el extra o el modelo, simplemente no se carga y la ruta
correspondiente responde 503. Nada se descarga aquí; los modelos se obtienen con `ArtifactStore`.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from aidivid.ai.providers import AIUnavailableError, Transcriber
from aidivid.ai.reframe import SubjectDetector

# Rutas relativas dentro de la carpeta de modelos (ver tools/manifest.toml).
WHISPER_DIR = "whisper-base"
CLIP_FILE = "clip-vit-b32/open_clip_model.safetensors"
DEMUCS_DIR = "demucs"
U2NET_FILE = "rembg/u2net.onnx"
YUNET_FILE = "face/face_detection_yunet_2023mar.onnx"
PIPER_VOICE = "piper/es/es_ES/davefx/medium/es_ES-davefx-medium.onnx"


class VisualSearcher(Protocol):
    def find(
        self, source: Path, query: str, k: int, every_s: float
    ) -> list[tuple[float, float]]: ...


class StemSplitter(Protocol):
    def separate(
        self, source: Path, out_dir: Path, *, voice_and_rest: bool = False
    ) -> dict[str, Path]: ...


class BackgroundCutter(Protocol):
    def remove(self, source: Path, output: Path) -> Path: ...


class Speaker(Protocol):
    def synthesize(self, text: str, output: Path) -> Path: ...


@dataclass(frozen=True)
class AITools:
    transcriber: Transcriber | None = None
    searcher: VisualSearcher | None = None
    stems: StemSplitter | None = None
    matting: BackgroundCutter | None = None
    speech: Speaker | None = None
    faces: SubjectDetector | None = None


class _ClipFinder:
    """Adapta `ClipSearcher` a la interfaz de una sola llamada (indexa y busca)."""

    def __init__(self, ffmpeg: str, model: Path) -> None:
        from aidivid.ai.visual_search import ClipSearcher  # noqa: PLC0415

        self._searcher = ClipSearcher(ffmpeg, model)

    def find(self, source: Path, query: str, k: int, every_s: float) -> list[tuple[float, float]]:
        index = self._searcher.index_video(source, every_s)
        return [(h.seconds, h.score) for h in self._searcher.search(query, index, k)]


def load_tools(models_dir: Path, ffmpeg: str | None) -> tuple[AITools, list[str]]:
    """Carga lo que se pueda; devuelve las herramientas y los avisos de lo que no."""
    notes: list[str] = []
    transcriber = searcher = stems = matting = speech = faces = None

    def attempt(name: str, build):  # type: ignore[no-untyped-def]
        try:
            return build()
        except (AIUnavailableError, OSError, RuntimeError, ValueError) as exc:
            notes.append(f"{name}: {exc}")
            return None

    from aidivid.ai.whisper import WhisperTranscriber  # noqa: PLC0415

    whisper_dir = models_dir / WHISPER_DIR
    if whisper_dir.is_dir():
        transcriber = attempt("transcripción", lambda: WhisperTranscriber(whisper_dir))
    if ffmpeg is None:
        notes.append("falta ffmpeg: sin búsqueda visual, stems ni quitar fondo")
    else:
        from aidivid.ai.matting import BackgroundRemover  # noqa: PLC0415
        from aidivid.ai.stems import StemSeparator  # noqa: PLC0415

        if (models_dir / CLIP_FILE).is_file():
            clip = models_dir / CLIP_FILE
            searcher = attempt("búsqueda visual", lambda: _ClipFinder(ffmpeg, clip))
        if (models_dir / DEMUCS_DIR).is_dir():
            stems = attempt("stems", lambda: StemSeparator(ffmpeg, models_dir / DEMUCS_DIR))
        if (models_dir / U2NET_FILE).is_file():
            u2net = models_dir / U2NET_FILE
            matting = attempt("quitar fondo", lambda: BackgroundRemover(ffmpeg, u2net))
        if (models_dir / YUNET_FILE).is_file():
            yunet = models_dir / YUNET_FILE
            from aidivid.ai.faces import FaceTracker  # noqa: PLC0415

            faces = attempt("seguimiento de rostros", lambda: FaceTracker(ffmpeg, yunet))
    voice = models_dir / PIPER_VOICE
    if voice.is_file():
        from aidivid.ai.tts import PiperSynthesizer  # noqa: PLC0415

        speech = attempt("voz", lambda: PiperSynthesizer(voice))
    return AITools(transcriber, searcher, stems, matting, speech, faces), notes
