"""Fixtures comunes: bloqueo de red saliente y medios de prueba generados con ffmpeg."""

from __future__ import annotations

import ipaddress
import shutil
import socket
import subprocess
from pathlib import Path
from typing import Any

import pytest

_REAL_CONNECT = socket.socket.connect
_REAL_CONNECT_EX = socket.socket.connect_ex


def _is_loopback(address: Any) -> bool:
    if isinstance(address, tuple) and address and isinstance(address[0], str):
        host = address[0]
        if host == "localhost":
            return True
        try:
            return ipaddress.ip_address(host).is_loopback
        except ValueError:
            return False
    return not isinstance(address, tuple)  # sockets Unix/AF_UNIX no salen de la máquina


class OutboundNetworkError(AssertionError):
    """Se intentó una conexión fuera del equipo (viola C-04)."""


@pytest.fixture(autouse=True)
def no_outbound_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Falla cualquier conexión que no sea de bucle local (modo sin red, C-04)."""

    def connect(self: socket.socket, address: Any) -> None:
        if not _is_loopback(address):
            raise OutboundNetworkError(f"conexion saliente bloqueada: {address!r}")
        _REAL_CONNECT(self, address)

    def connect_ex(self: socket.socket, address: Any) -> int:
        if not _is_loopback(address):
            raise OutboundNetworkError(f"conexion saliente bloqueada: {address!r}")
        return _REAL_CONNECT_EX(self, address)

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket.socket, "connect_ex", connect_ex)


def _ffmpeg() -> str | None:
    import os  # noqa: PLC0415

    return os.environ.get("AIDIVID_FFMPEG") or shutil.which("ffmpeg")


requires_ffmpeg = pytest.mark.skipif(
    _ffmpeg() is None or shutil.which("ffprobe") is None, reason="ffmpeg/ffprobe no disponibles"
)


def _generate(path: Path, *args: str) -> Path:
    ffmpeg = _ffmpeg()
    assert ffmpeg
    subprocess.run(
        [ffmpeg, "-v", "error", "-y", *args, str(path)],
        check=True,
        capture_output=True,
        timeout=60,
    )
    return path


@pytest.fixture(scope="session")
def sample_video(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Vídeo sintético de 2 s (320x240, H.264 + AAC), generado en la prueba."""
    out = tmp_path_factory.mktemp("media") / "clip.mp4"
    return _generate(
        out,
        "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=25:duration=2",
        "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=2",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
    )  # fmt: skip


@pytest.fixture(scope="session")
def sample_audio(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("media") / "tone.wav"
    return _generate(out, "-f", "lavfi", "-i", "sine=frequency=330:duration=1")


@pytest.fixture(scope="session")
def speech_gaps_video(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Vídeo de 5 s: tono 0-1 s, silencio 1-3 s, tono 3-5 s (para detectar silencios)."""
    out = tmp_path_factory.mktemp("media") / "gaps.mp4"
    return _generate(
        out,
        "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=25:duration=5",
        "-f", "lavfi", "-i",
        "aevalsrc='if(between(t,1,3),0,0.5*sin(2*PI*440*t))':s=48000:d=5",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
    )  # fmt: skip
