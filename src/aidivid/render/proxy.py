"""Proxies de previsualización (F-05): copias ligeras para que 4K se vea fluido en el monitor.

La exportación SIEMPRE usa el medio original; el proxy solo sirve para reproducir. Se genera en
`<proyecto>/cache/proxies/` con el mismo codificador que la exportación H.264 (el que haya).
"""

from __future__ import annotations

import subprocess  # nosec B404 - solo ffmpeg con argumentos fijos
from pathlib import Path

from aidivid.core.project import MediaRef
from aidivid.media.tools import find_tool
from aidivid.render.errors import RenderError
from aidivid.render.profiles import PROFILES, available_encoders, candidate_encoders

PROXY_HEIGHT = 540
PROXY_MIN_SOURCE_HEIGHT = 1080  # por debajo de esto el original ya es fluido
PROXY_TIMEOUT_S = 3600.0
_X264 = ("-crf", "28", "-preset", "veryfast", "-g", "15", "-pix_fmt", "yuv420p")


def needs_proxy(media: MediaRef) -> bool:
    return media.kind == "video" and (media.height or 0) >= PROXY_MIN_SOURCE_HEIGHT


def proxy_path(cache_dir: Path, media: MediaRef) -> Path:
    return cache_dir / "proxies" / f"{media.fingerprint.removeprefix('sha256:')}.mp4"


def ensure_proxy(cache_dir: Path, media: MediaRef, ffmpeg: str | None = None) -> Path:
    """Devuelve el proxy (lo crea si falta). Lanza `RenderError` si no se puede."""
    target = proxy_path(cache_dir, media)
    if target.is_file():
        return target
    exe = ffmpeg or find_tool("ffmpeg")
    encoders = candidate_encoders(PROFILES["mp4-h264"], available_encoders(exe))
    if not encoders:
        raise RenderError("este ffmpeg no tiene un codificador H.264 para el proxy")
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.stem + ".part.mp4")
    failure = "sin intentos"
    for name, args in encoders:
        enc_args = _X264 if name == "libx264" else args
        cmd = [
            exe, "-v", "error", "-nostdin", "-protocol_whitelist", "file", "-i", media.path,
            "-vf", f"scale=-2:{PROXY_HEIGHT}", "-c:v", name, *enc_args,
            "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", "-f", "mp4", "-y", str(part),
        ]  # fmt: skip
        try:
            done = subprocess.run(  # noqa: S603  # nosec B603 - lista fija, sin shell
                cmd, capture_output=True, text=True, timeout=PROXY_TIMEOUT_S, check=False,
                stdin=subprocess.DEVNULL,
            )  # fmt: skip
        except subprocess.TimeoutExpired:
            part.unlink(missing_ok=True)
            raise RenderError("el proxy tardó demasiado en generarse") from None
        if done.returncode == 0 and part.is_file():
            part.replace(target)
            return target
        part.unlink(missing_ok=True)
        tail = done.stderr.strip().splitlines()[-1:] or [str(done.returncode)]
        failure = f"{name}: {tail[0]}"
    raise RenderError(f"no se pudo generar el proxy ({failure})")
