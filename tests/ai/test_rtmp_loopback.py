"""Emisión RTMP de extremo a extremo contra un receptor local en 127.0.0.1 (nada sale de la máquina)."""

from __future__ import annotations

import shutil
import socket
import subprocess
import time
from pathlib import Path

import pytest

from aidivid.capture.rtmp import build_stream_args

FFMPEG = shutil.which("ffmpeg")
pytestmark = pytest.mark.skipif(FFMPEG is None, reason="ffmpeg no disponible")


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def test_stream_to_local_receiver(tmp_path: Path) -> None:
    assert FFMPEG
    encoders = subprocess.run(
        [FFMPEG, "-hide_banner", "-encoders"], capture_output=True, text=True, check=True
    ).stdout
    if "libx264" not in encoders:
        pytest.skip("sin libx264")
    src = tmp_path / "src.mkv"
    subprocess.run(
        [FFMPEG, "-v", "error", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=15:duration=3",
         "-f", "lavfi", "-i", "sine=frequency=440:duration=3", "-c:v", "libx264", "-c:a", "aac",
         "-shortest", str(src), "-y"],
        check=True,
    )  # fmt: skip
    out = tmp_path / "received.flv"
    url = f"rtmp://127.0.0.1:{_free_port()}/live/test"
    recv = subprocess.Popen(
        [FFMPEG, "-v", "error", "-listen", "1", "-timeout", "20", "-i", url, "-c", "copy",
         str(out), "-y"],
        stdin=subprocess.DEVNULL,
    )  # fmt: skip
    try:
        time.sleep(1.5)
        sent = subprocess.run(
            build_stream_args(FFMPEG, src, url, video_kbps=800), check=False, timeout=60
        )
        recv.wait(timeout=30)
    finally:
        if recv.poll() is None:
            recv.kill()
    assert sent.returncode == 0
    assert out.exists()
    assert out.stat().st_size > 5000
