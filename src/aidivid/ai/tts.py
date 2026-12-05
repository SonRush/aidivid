"""Voz sintética local con Piper (F-18, solo voces predefinidas: sin clonación de voz).

Usa una voz YA descargada (`.onnx` + `.onnx.json`); nunca descarga nada. El audio sale como WAV
mono para importarlo como medio. No se implementa clonación: exigiría un aviso de consentimiento.
"""

from __future__ import annotations

import wave
from pathlib import Path

from aidivid.ai.providers import AIUnavailableError

MAX_CHARS = 5_000


class PiperSynthesizer:
    def __init__(self, voice_model: Path) -> None:
        try:
            from piper import PiperVoice  # noqa: PLC0415
        except ImportError as exc:
            raise AIUnavailableError(
                "falta piper-tts: instala el extra opcional 'voice' (uv sync --extra voice)"
            ) from exc
        if not voice_model.is_file() or not voice_model.with_suffix(".onnx.json").is_file():
            raise AIUnavailableError("la voz de Piper no está instalada (.onnx y .onnx.json)")
        self._voice = PiperVoice.load(str(voice_model))

    def synthesize(self, text: str, output: Path) -> Path:
        """Escribe `text` en `output` (WAV). Rechaza textos vacíos o demasiado largos."""
        clean = text.strip()
        if not clean or len(clean) > MAX_CHARS:
            raise AIUnavailableError(f"el texto debe tener entre 1 y {MAX_CHARS} caracteres")
        if output.suffix.lower() != ".wav":
            raise AIUnavailableError("el destino debe ser .wav")
        with wave.open(str(output), "wb") as wav:
            self._voice.synthesize_wav(clean, wav)
        return output
