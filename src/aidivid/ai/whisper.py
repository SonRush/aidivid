"""Adaptador opcional de faster-whisper (instalar con `uv sync --extra ai`; modelo con permiso)."""

from __future__ import annotations

from pathlib import Path

from aidivid.ai.providers import AIUnavailableError, Segment, Word


class WhisperTranscriber:
    """Transcribe con un modelo YA descargado; nunca descarga nada por sí mismo."""

    def __init__(self, model_dir: Path, device: str = "cpu") -> None:
        try:
            from faster_whisper import WhisperModel  # noqa: PLC0415
        except ImportError as exc:
            raise AIUnavailableError(
                "falta faster-whisper: instala el extra opcional 'ai' (uv sync --extra ai)"
            ) from exc
        if not model_dir.is_dir():
            raise AIUnavailableError("el modelo de transcripción no está instalado")
        self._model = WhisperModel(str(model_dir), device=device, local_files_only=True)

    def transcribe(self, path: Path, language: str | None = None) -> list[Segment]:
        segments, _info = self._model.transcribe(str(path), language=language, word_timestamps=True)
        return [
            Segment(
                s.text,
                float(s.start),
                float(s.end),
                tuple(Word(w.word, float(w.start), float(w.end)) for w in (s.words or [])),
            )
            for s in segments
        ]
