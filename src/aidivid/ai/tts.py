"""Voz sintética local con Piper (F-18, solo voces predefinidas: sin clonación de voz).

Piper (`piper-tts`) es GPL-3.0, así que **no se importa ni es dependencia del proyecto**
(regla 1 de `docs/license-audit.md`): se ejecuta como proceso externo, igual que ffmpeg.
Instálalo tú (`pip install piper-tts` en cualquier entorno) y pasa su comando. Usa una voz YA
descargada (`.onnx` + `.onnx.json`); nunca descarga nada. No se implementa clonación de voz:
exigiría un aviso de consentimiento.
"""

from __future__ import annotations

import importlib.util
import subprocess  # nosec B404 - proceso externo conocido, lista fija, sin shell
import sys
from collections.abc import Sequence
from pathlib import Path

from aidivid.ai.providers import AIUnavailableError

MAX_CHARS = 5_000
TIMEOUT_S = 300.0


class PiperSynthesizer:
    def __init__(self, voice_model: Path, command: Sequence[str] | None = None) -> None:
        if not voice_model.is_file() or not voice_model.with_suffix(".onnx.json").is_file():
            raise AIUnavailableError("la voz de Piper no está instalada (.onnx y .onnx.json)")
        if command is None and importlib.util.find_spec("piper") is None:
            raise AIUnavailableError("Piper no está instalado (se instala aparte: es GPL)")
        self._voice = voice_model
        self._command = list(command) if command else [sys.executable, "-m", "piper"]

    def synthesize(self, text: str, output: Path) -> Path:
        """Escribe `text` en `output` (WAV). Rechaza textos vacíos o demasiado largos."""
        clean = " ".join(text.split())
        if not clean or len(clean) > MAX_CHARS:
            raise AIUnavailableError(f"el texto debe tener entre 1 y {MAX_CHARS} caracteres")
        if output.suffix.lower() != ".wav":
            raise AIUnavailableError("el destino debe ser .wav")
        args = [*self._command, "-m", str(self._voice), "-f", str(output)]
        try:
            done = subprocess.run(  # noqa: S603  # nosec B603 - lista fija, sin shell, con tiempo máximo
                args, input=clean.encode("utf-8"), capture_output=True, timeout=TIMEOUT_S,
                check=False,
            )  # fmt: skip
        except (OSError, subprocess.SubprocessError) as exc:
            raise AIUnavailableError("no se pudo ejecutar Piper (¿está instalado?)") from exc
        if done.returncode != 0 or not output.is_file():
            raise AIUnavailableError("Piper no pudo sintetizar el texto")
        return output
