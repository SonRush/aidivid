"""Grabación de pantalla y micrófono con ffmpeg (`gdigrab` + `dshow`), recuperable ante caídas.

* Sin *hooks* globales de teclado/ratón: solo se captura imagen y audio.
* El destino es Matroska (`.mkv`): si el proceso muere, el archivo sigue siendo reproducible.
* Solo se graba cuando el usuario lo pide; nada se inicia solo.
"""

from __future__ import annotations

import re
import subprocess  # nosec B404 - solo ffmpeg con argumentos fijos
import threading
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from aidivid.core.errors import AIDividError

DEVICE_RE = re.compile(r'"([^"\r\n]{1,200})"\s+\((audio|video|none)\)')
SAFE_DEVICE = re.compile(r"^[^\x00-\x1f\"=]{1,200}$")


class CaptureError(AIDividError):
    """Error de captura."""


@dataclass(frozen=True)
class Region:
    x: int
    y: int
    width: int
    height: int


def parse_dshow_devices(stderr: str) -> dict[str, list[str]]:
    """Dispositivos DirectShow detectados (salida de `-list_devices true -f dshow`)."""
    out: dict[str, list[str]] = {"audio": [], "video": []}
    for name, kind in DEVICE_RE.findall(stderr):
        if kind in out and name not in out[kind]:
            out[kind].append(name)
    return out


def build_record_args(
    ffmpeg: str,
    output: Path,
    *,
    fps: int = 30,
    microphone: str | None = None,
    region: Region | None = None,
    inputs: Sequence[str] | None = None,
) -> list[str]:
    """Argumentos de ffmpeg para grabar el escritorio (y opcionalmente un micrófono).

    `inputs` sustituye la fuente de vídeo (solo para pruebas sin pantalla).
    """
    if not 1 <= fps <= 120:
        raise CaptureError("fps fuera de rango")
    if output.suffix.lower() != ".mkv":
        raise CaptureError("el destino debe ser .mkv (recuperable ante caídas)")
    args = [ffmpeg, "-hide_banner", "-v", "error", "-y"]  # sin -nostdin: `q` por stdin
    if inputs is not None:
        args += list(inputs)
    else:
        args += ["-f", "gdigrab", "-framerate", str(fps)]
        if region is not None:
            if (
                min(region.x, region.y) < 0
                or not 16 <= region.width <= 16384
                or not (16 <= region.height <= 16384)
            ):
                raise CaptureError("región de captura no válida")
            args += ["-offset_x", str(region.x), "-offset_y", str(region.y),
                     "-video_size", f"{region.width}x{region.height}"]  # fmt: skip
        args += ["-i", "desktop"]
    if microphone is not None:
        if not SAFE_DEVICE.match(microphone):
            raise CaptureError("nombre de micrófono no válido")
        args += ["-f", "dshow", "-i", f"audio={microphone}"]
    args += ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "20", "-pix_fmt", "yuv420p"]
    if microphone is not None:
        args += ["-c:a", "aac", "-b:a", "160k"]
    # Vaciado continuo y un fotograma clave por segundo: una caída deja un .mkv recuperable.
    args += ["-g", str(fps), "-flush_packets", "1", "-f", "matroska", str(output)]
    return args


class Recorder:
    """Proceso de grabación: `start()` lo lanza y `stop()` lo cierra limpiamente (envía `q`)."""

    def __init__(self, args: list[str]) -> None:
        self._args = args
        self._proc: subprocess.Popen[bytes] | None = None
        self._lock = threading.Lock()

    @property
    def running(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def start(self) -> None:
        with self._lock:
            if self._proc is not None:
                raise CaptureError("la grabación ya se inició")
            self._proc = subprocess.Popen(  # noqa: S603  # nosec B603 - lista fija, sin shell
                self._args, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )  # fmt: skip

    def stop(self, timeout: float = 15.0) -> int:
        with self._lock:
            proc = self._proc
            if proc is None:
                raise CaptureError("no hay grabación en curso")
            if proc.poll() is None and proc.stdin is not None:
                try:
                    proc.stdin.write(b"q")
                    proc.stdin.flush()
                except OSError:
                    pass
            try:
                code = proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                proc.kill()
                code = proc.wait()
            self._proc = None
            return code


def recover(ffmpeg: str, broken: Path, timeout: float = 600.0) -> Path:
    """Re-empaqueta (sin recodificar) una grabación cortada para que tenga índice y duración."""
    fixed = broken.with_name(broken.stem + ".recovered.mkv")
    done = subprocess.run(  # noqa: S603  # nosec B603 - lista fija, sin shell
        [ffmpeg, "-v", "error", "-nostdin", "-y", "-i", str(broken), "-c", "copy", str(fixed)],
        capture_output=True, timeout=timeout, check=False, stdin=subprocess.DEVNULL,
    )  # fmt: skip
    if done.returncode != 0 or not fixed.is_file() or fixed.stat().st_size == 0:
        fixed.unlink(missing_ok=True)
        raise CaptureError("no se pudo recuperar la grabación")
    return fixed
