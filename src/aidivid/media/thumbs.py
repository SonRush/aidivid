"""Miniaturas JPEG con `ffmpeg`, guardadas en la caché del proyecto por huella."""

from __future__ import annotations

import subprocess  # nosec B404 - solo ffmpeg con argumentos fijos
from pathlib import Path

from aidivid.core.project import MediaRef
from aidivid.media.probe import MediaError
from aidivid.media.tools import find_tool

THUMB_TIMEOUT_S = 30.0
THUMB_WIDTH = 320


def thumbnail_path(cache_dir: Path, media: MediaRef) -> Path:
    """Ruta de caché de la miniatura (la huella excluye caracteres peligrosos)."""
    return cache_dir / "thumbs" / f"{media.fingerprint.removeprefix('sha256:')}.jpg"


def ensure_thumbnail(cache_dir: Path, media: MediaRef) -> Path:
    """Devuelve la miniatura, generándola si no existe."""
    target = thumbnail_path(cache_dir, media)
    if target.is_file():
        return target
    if media.kind == "audio":
        raise MediaError("los medios de audio no tienen miniatura")
    target.parent.mkdir(parents=True, exist_ok=True)
    seek = max((media.duration_s or 0.0) / 2, 0.0)
    cmd = [
        find_tool("ffmpeg"),
        "-v",
        "error",
        "-protocol_whitelist",
        "file",
        "-ss",
        f"{seek:.3f}",
        "-i",
        media.path,
        "-frames:v",
        "1",
        "-vf",
        f"scale={THUMB_WIDTH}:-2",
        "-y",
        str(target),
    ]
    try:
        done = subprocess.run(  # noqa: S603  # nosec B603 - lista fija, sin shell, con tiempo máximo
            cmd,
            capture_output=True,
            timeout=THUMB_TIMEOUT_S,
            check=False,
            stdin=subprocess.DEVNULL,
        )
    except subprocess.TimeoutExpired as exc:
        raise MediaError("la miniatura tardó demasiado") from exc
    if done.returncode != 0 or not target.is_file():
        target.unlink(missing_ok=True)
        raise MediaError("no se pudo generar la miniatura")
    return target
