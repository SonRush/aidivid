"""Sondeo y huella de medios con `ffprobe`. Los medios son entrada hostil (amenaza T-05)."""

from __future__ import annotations

import hashlib
import json
import subprocess  # nosec B404 - solo ffprobe/ffmpeg con argumentos fijos
import uuid
from pathlib import Path
from typing import Any

from aidivid.core.project import MediaKind, MediaRef
from aidivid.media.tools import find_tool

PROBE_TIMEOUT_S = 30.0
HASH_CHUNK = 1024 * 1024
IMAGE_FORMATS = frozenset({"image2", "png_pipe", "jpeg_pipe", "webp_pipe", "bmp_pipe", "tiff_pipe"})


class MediaError(Exception):
    """El medio no es válido o no es compatible."""


def safe_media_path(raw: str) -> Path:
    """Valida una ruta de entrada: debe ser un archivo regular existente (sin dispositivos)."""
    if not raw or "\x00" in raw:
        raise MediaError("ruta vacía o con caracteres no válidos")
    path = Path(raw).expanduser()
    if not path.is_absolute():
        raise MediaError("la ruta del medio debe ser absoluta")
    try:
        resolved = path.resolve(strict=True)
    except OSError as exc:
        raise MediaError("el archivo no existe o no es accesible") from exc
    if not resolved.is_file():
        raise MediaError("la ruta no es un archivo regular")
    return resolved


def fingerprint(path: Path) -> str:
    """Huella `sha256:<hex>` del contenido completo."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(HASH_CHUNK):
            digest.update(chunk)
    return f"sha256:{digest.hexdigest()}"


def _run_ffprobe(path: Path) -> dict[str, Any]:
    cmd = [
        find_tool("ffprobe"),
        "-v",
        "error",
        "-protocol_whitelist",
        "file",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        "-i",
        str(path),
    ]
    try:
        done = subprocess.run(  # noqa: S603  # nosec B603 - lista fija, sin shell, con tiempo máximo
            cmd,
            capture_output=True,
            text=True,
            timeout=PROBE_TIMEOUT_S,
            check=False,
            stdin=subprocess.DEVNULL,
        )
    except subprocess.TimeoutExpired as exc:
        raise MediaError("ffprobe tardó demasiado en leer el archivo") from exc
    if done.returncode != 0:
        raise MediaError("formato no soportado o archivo corrupto")
    try:
        data = json.loads(done.stdout)
    except ValueError as exc:
        raise MediaError("ffprobe devolvió una salida no válida") from exc
    if not isinstance(data, dict) or not data.get("streams"):
        raise MediaError("el archivo no contiene flujos de audio ni vídeo")
    return data


def _kind(data: dict[str, Any], has_video: bool) -> MediaKind:
    format_name = str(data.get("format", {}).get("format_name", ""))
    if has_video and any(name in IMAGE_FORMATS for name in format_name.split(",")):
        return "image"
    return "video" if has_video else "audio"


def probe_media(raw_path: str) -> MediaRef:
    """Sondea el archivo y devuelve su referencia con huella; lanza `MediaError` si falla."""
    path = safe_media_path(raw_path)
    data = _run_ffprobe(path)
    streams: list[dict[str, Any]] = data["streams"]
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if video is None and audio is None:
        raise MediaError("el archivo no contiene flujos de audio ni vídeo")
    if video is not None and not (
        int(video.get("width") or 0) > 0 and int(video.get("height") or 0) > 0
    ):
        raise MediaError("la imagen o el vídeo está dañado (sin dimensiones)")
    kind = _kind(data, video is not None)
    duration = data.get("format", {}).get("duration")
    return MediaRef(
        id=str(uuid.uuid4()),
        path=str(path),
        kind=kind,
        fingerprint=fingerprint(path),
        duration_s=round(float(duration), 3) if duration not in (None, "N/A") else None,
        width=int(video["width"]) if video and "width" in video else None,
        height=int(video["height"]) if video and "height" in video else None,
        video_codec=str(video["codec_name"]) if video and "codec_name" in video else None,
        audio_codec=str(audio["codec_name"]) if audio and "codec_name" in audio else None,
    )
