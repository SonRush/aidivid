"""Separación de voz/batería/bajo/otros con Demucs local (F-20), sin red.

Usa el modelo `htdemucs` YA descargado (carpeta con el `.th`; extra `stems`, que requiere torch).
Decodifica y escribe con un `ffmpeg` inyectado (sin torchaudio). Salida: un WAV por pista.
"""

from __future__ import annotations

import subprocess  # nosec B404 - ffmpeg conocido, lista fija, sin shell
from pathlib import Path
from typing import Any

import numpy as np

from aidivid.ai.providers import AIUnavailableError

RATE = 44_100
MAX_SECONDS = 1_200


def _ffmpeg(args: list[str], stdin: bytes | None = None, timeout: float = 600.0) -> bytes:
    try:
        done = subprocess.run(  # noqa: S603  # nosec B603 - lista fija, sin shell
            args, input=stdin, capture_output=True, timeout=timeout, check=False
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise AIUnavailableError("no se pudo ejecutar ffmpeg") from exc
    if done.returncode != 0:
        raise AIUnavailableError("ffmpeg no pudo procesar el audio")
    return done.stdout


class StemSeparator:
    def __init__(self, ffmpeg: str, model_dir: Path) -> None:
        try:
            import torch  # noqa: PLC0415
            from demucs.repo import LocalRepo  # noqa: PLC0415
        except ImportError as exc:
            raise AIUnavailableError("falta el extra opcional 'stems' (demucs, torch)") from exc
        if not model_dir.is_dir():
            raise AIUnavailableError("el modelo Demucs no está instalado")
        self._ffmpeg, self._torch = ffmpeg, torch
        repo = LocalRepo(model_dir)
        self._model: Any = repo.get_model("955717e8").eval()  # htdemucs

    @property
    def sources(self) -> list[str]:
        return list(self._model.sources)

    def separate(
        self, source: Path, out_dir: Path, *, voice_and_rest: bool = False
    ) -> dict[str, Path]:
        """Cuatro pistas (drums, bass, other, vocals) o, con `voice_and_rest`, solo
        `vocals` y `rest` (todo lo que no es voz: música y efectos)."""
        from demucs.apply import apply_model  # noqa: PLC0415

        base = [self._ffmpeg, "-hide_banner", "-v", "error", "-nostdin"]
        raw = _ffmpeg(
            [*base, "-i", str(source), "-t", str(MAX_SECONDS), "-f", "f32le", "-ac", "2",
             "-ar", str(RATE), "-"]
        )  # fmt: skip
        samples = np.frombuffer(raw, dtype=np.float32)
        if samples.size < RATE * 2:
            raise AIUnavailableError("audio vacío o demasiado corto")
        wav = self._torch.from_numpy(samples.reshape(-1, 2).T.copy())
        ref = wav.mean(0)
        mean, std = ref.mean(), ref.std().clamp_min(1e-8)
        with self._torch.no_grad():
            stems = apply_model(
                self._model, ((wav - mean) / std)[None], device="cpu", split=True, overlap=0.25
            )[0]
        stems = stems * std + mean
        out_dir.mkdir(parents=True, exist_ok=True)
        named = list(zip(self.sources, stems, strict=True))
        if voice_and_rest:
            vocals = next(s for n, s in named if n == "vocals")
            rest = sum(s for n, s in named if n != "vocals")
            named = [("vocals", vocals), ("rest", rest)]
        result: dict[str, Path] = {}
        for name, stem in named:
            data = stem.clamp(-1, 1).T.contiguous().numpy().astype(np.float32).tobytes()
            target = out_dir / f"{source.stem}-{name}.wav"
            _ffmpeg(
                [*base, "-y", "-f", "f32le", "-ac", "2", "-ar", str(RATE), "-i", "-",
                 "-c:a", "pcm_s16le", str(target)],
                stdin=data,
            )  # fmt: skip
            result[name] = target
        return result


def replace_audio(ffmpeg: str, video: Path, audio: Path, output: Path) -> Path:
    """Copia la imagen de `video` y le pone `audio` en lugar del sonido original (MP4/AAC)."""
    if output.suffix.lower() != ".mp4":
        raise AIUnavailableError("el destino debe ser .mp4")
    _ffmpeg(
        [ffmpeg, "-hide_banner", "-v", "error", "-nostdin", "-y", "-i", str(video),
         "-i", str(audio), "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
         "-c:a", "aac", "-b:a", "192k", str(output)],
        timeout=1800.0,
    )  # fmt: skip
    return output
