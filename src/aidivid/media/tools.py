"""Localización de `ffmpeg` y `ffprobe` (variables `AIDIVID_FFMPEG` / `AIDIVID_FFPROBE`)."""

from __future__ import annotations

import os
import shutil


class ToolMissingError(RuntimeError):
    """Falta una herramienta externa necesaria."""


def find_tool(name: str) -> str:
    """Devuelve la ruta del ejecutable `name` o lanza `ToolMissingError`."""
    override = os.environ.get(f"AIDIVID_{name.upper()}")
    found = override or shutil.which(name)
    if not found:
        raise ToolMissingError(
            f"No se encontró {name}. Instala FFmpeg o define AIDIVID_{name.upper()}."
        )
    return found
