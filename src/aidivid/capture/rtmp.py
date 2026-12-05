"""Transmisión RTMP (F-25): solo construye el comando; no hay red aquí ni se guardan claves.

La URL (con su clave de transmisión) la escribe el usuario en cada uso; nunca se persiste ni se
registra en claro (`redact`).
"""

from __future__ import annotations

import urllib.parse
from pathlib import Path

from aidivid.capture.screen import CaptureError


def validate_url(url: str) -> urllib.parse.ParseResult:
    if any(ch.isspace() or ord(ch) < 32 for ch in url) or len(url) > 2048:
        raise CaptureError("URL de transmisión no válida")
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("rtmp", "rtmps") or not parsed.hostname:
        raise CaptureError("solo se admiten destinos rtmp:// o rtmps://")
    return parsed


def redact(url: str) -> str:
    """Muestra solo esquema y servidor (la ruta suele contener la clave de transmisión)."""
    try:
        parsed = validate_url(url)
    except CaptureError:
        return "<url no válida>"
    return f"{parsed.scheme}://{parsed.hostname}/…"


def build_stream_args(
    ffmpeg: str, source: Path, url: str, *, video_kbps: int = 4500, audio_kbps: int = 160
) -> list[str]:
    validate_url(url)
    if not 300 <= video_kbps <= 50_000 or not 32 <= audio_kbps <= 512:
        raise CaptureError("tasa de bits fuera de rango")
    return [
        ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-re", "-i", str(source),
        "-c:v", "libx264", "-preset", "veryfast", "-b:v", f"{video_kbps}k",
        "-maxrate", f"{video_kbps}k", "-bufsize", f"{video_kbps * 2}k", "-g", "60",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", f"{audio_kbps}k", "-ar", "44100",
        "-f", "flv", url,
    ]  # fmt: skip
