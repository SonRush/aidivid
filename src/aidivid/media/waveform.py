"""Forma de onda PNG del audio de un medio (caché por huella)."""

from __future__ import annotations

import subprocess  # nosec B404 - solo ffmpeg con argumentos fijos
from pathlib import Path

from aidivid.core.project import MediaRef
from aidivid.media.probe import MediaError
from aidivid.media.tools import find_tool

WAVE_TIMEOUT_S = 60.0


def ensure_waveform(cache_dir: Path, media: MediaRef, width: int = 800, height: int = 120) -> Path:
    if not media.audio_codec:
        raise MediaError("el medio no tiene audio")
    target = cache_dir / "waveforms" / f"{media.fingerprint.removeprefix('sha256:')}.png"
    if target.is_file():
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        find_tool("ffmpeg"), "-v", "error", "-protocol_whitelist", "file", "-i", media.path,
        "-filter_complex", f"aformat=channel_layouts=mono,showwavespic=s={width}x{height}",
        "-frames:v", "1", "-y", str(target),
    ]  # fmt: skip
    try:
        done = subprocess.run(  # noqa: S603  # nosec B603 - lista fija, sin shell
            cmd, capture_output=True, timeout=WAVE_TIMEOUT_S, check=False, stdin=subprocess.DEVNULL
        )
    except subprocess.TimeoutExpired as exc:
        raise MediaError("la forma de onda tardó demasiado") from exc
    if done.returncode != 0 or not target.is_file():
        target.unlink(missing_ok=True)
        raise MediaError("no se pudo generar la forma de onda")
    return target
