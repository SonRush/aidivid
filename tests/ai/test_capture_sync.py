"""F-23, F-24, F-25: sincronía por audio, captura recuperable y comandos de transmisión."""

from __future__ import annotations

import subprocess
import time
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from aidivid.audio.sync import RATE, SyncError, decode_mono, estimate_offset
from aidivid.capture.rtmp import build_stream_args, redact, validate_url
from aidivid.capture.screen import (
    CaptureError,
    Recorder,
    Region,
    build_record_args,
    parse_dshow_devices,
    recover,
)
from aidivid.media.probe import probe_media
from aidivid.media.tools import find_tool
from aidivid.server.app import create_app
from aidivid.server.models import CaptureStartIn
from tests.conftest import _generate, requires_ffmpeg

TOKEN = "t" * 43
AUTH = {"Authorization": f"Bearer {TOKEN}"}


# ------------------------------------------------------------------------ sincronía
def test_offset_estimation_on_synthetic_signal() -> None:
    rng = np.random.default_rng(7)
    x = rng.standard_normal(RATE * 5).astype(np.float32)
    delayed = np.concatenate([np.zeros(int(0.7 * RATE), np.float32), x * 0.4])
    offset, confidence = estimate_offset(x, delayed)
    assert abs(offset - 0.7) < 1 / 25  # dentro de ±1 fotograma a 25 fps
    assert confidence > 0.9
    early, _ = estimate_offset(x, x[int(0.5 * RATE) :])
    assert abs(early + 0.5) < 1 / 25


def test_offset_rejects_silence() -> None:
    with pytest.raises(SyncError, match="silencioso"):
        estimate_offset(np.zeros(100, np.float32), np.ones(100, np.float32))


@requires_ffmpeg
def test_offset_on_real_media(tmp_path: Path) -> None:
    base = ("-f", "lavfi", "-i", "anoisesrc=d=4:c=pink:r=44100:seed=3")
    ref = _generate(tmp_path / "ref.wav", *base)
    late = _generate(tmp_path / "late.wav", *base, "-af", "adelay=600:all=1")
    ffmpeg = find_tool("ffmpeg")
    offset, confidence = estimate_offset(
        decode_mono(ffmpeg, str(ref)), decode_mono(ffmpeg, str(late))
    )
    assert abs(offset - 0.6) < 1 / 25
    assert confidence > 0.5
    with pytest.raises(SyncError):
        decode_mono(ffmpeg, str(tmp_path / "no-existe.wav"))


@requires_ffmpeg
def test_multicam_sync_proposal_via_api(tmp_path: Path) -> None:
    base = ("-f", "lavfi", "-i", "anoisesrc=d=4:c=pink:r=44100:seed=5")
    ref = _generate(tmp_path / "a.wav", *base)
    late = _generate(tmp_path / "b.wav", *base, "-af", "adelay=800:all=1")
    client = TestClient(create_app(TOKEN), base_url="http://127.0.0.1:8000", headers=AUTH)
    client.post("/v1/projects", json={"folder": str(tmp_path / "p"), "name": "mc"})
    a = client.post("/v1/media", json={"path": str(ref)}).json()["id"]
    b = client.post("/v1/media", json={"path": str(late)}).json()["id"]

    def cmd(op: str, **args: object) -> None:
        assert client.post("/v1/commands", json={"op": op, "args": args}).status_code == 200

    cmd("add_track", id="A1", kind="audio")
    cmd("add_track", id="A2", kind="audio")
    cmd("insert_clip", id="ca", track_id="A1", media_id=a, start=50, source_in=0, duration=100)
    cmd("insert_clip", id="cb", track_id="A2", media_id=b, start=50, source_in=0, duration=100)
    response = client.post(
        "/v1/multicam/sync-proposals", json={"reference_clip_id": "ca", "clip_ids": ["cb"]}
    )
    assert response.status_code == 201, response.text
    move = response.json()["commands"][0]
    # La cámara 2 va 0,8 s retrasada (24 fotogramas a los 30 fps del proyecto): empieza antes.
    assert move["op"] == "move_clip"
    assert abs(move["args"]["start"] - (50 - 24)) <= 1
    bad = client.post(
        "/v1/multicam/sync-proposals", json={"reference_clip_id": "ca", "clip_ids": ["nada"]}
    )
    assert bad.status_code == 422


# ---------------------------------------------------------------------------- captura
DSHOW = """[dshow @ 0] DirectShow video devices
[dshow @ 0]  "Integrated Camera" (video)
[dshow @ 0]   Alternative name "@device_pnp_x"
[dshow @ 0] DirectShow audio devices
[dshow @ 0]  "Microphone (USB)" (audio)
[dshow @ 0]  "Stereo Mix" (audio)
"""


def test_parse_dshow_devices() -> None:
    found = parse_dshow_devices(DSHOW)
    assert found == {"audio": ["Microphone (USB)", "Stereo Mix"], "video": ["Integrated Camera"]}


def test_record_args_and_validation(tmp_path: Path) -> None:
    out = tmp_path / "rec.mkv"
    args = build_record_args("ffmpeg", out, fps=30, microphone="Microphone (USB)",
                             region=Region(10, 20, 640, 480))  # fmt: skip
    assert args[args.index("-f") + 1] == "gdigrab"
    assert "audio=Microphone (USB)" in args
    assert args[-1] == str(out)
    bad_calls: list[Callable[[], list[str]]] = [
        lambda: build_record_args("ffmpeg", tmp_path / "x.mp4"),
        lambda: build_record_args("ffmpeg", out, fps=0),
        lambda: build_record_args("ffmpeg", out, microphone='mi"c'),
        lambda: build_record_args("ffmpeg", out, region=Region(-1, 0, 640, 480)),
        lambda: build_record_args("ffmpeg", out, region=Region(0, 0, 4, 4)),
    ]
    for call in bad_calls:
        with pytest.raises(CaptureError):
            call()


TEST_SOURCE = ("-re", "-f", "lavfi", "-i", "testsrc2=size=160x120:rate=15")


@requires_ffmpeg
def test_recorder_stops_cleanly_and_file_is_playable(tmp_path: Path) -> None:
    out = tmp_path / "ok.mkv"
    recorder = Recorder(build_record_args(find_tool("ffmpeg"), out, inputs=TEST_SOURCE))
    recorder.start()
    with pytest.raises(CaptureError, match="ya se inició"):
        recorder.start()
    time.sleep(1.5)
    assert recorder.running
    assert recorder.stop() == 0
    assert probe_media(str(out)).video_codec == "h264"
    with pytest.raises(CaptureError):
        recorder.stop()


@requires_ffmpeg
def test_killed_recording_is_still_recoverable(tmp_path: Path) -> None:
    out = tmp_path / "crash.mkv"
    proc = subprocess.Popen(
        build_record_args(find_tool("ffmpeg"), out, inputs=TEST_SOURCE),
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )  # fmt: skip
    deadline = time.monotonic() + 15
    while (not out.exists() or out.stat().st_size < 4096) and time.monotonic() < deadline:
        time.sleep(0.2)
    time.sleep(0.5)
    proc.kill()  # caída brusca: sin cierre limpio
    proc.wait()
    fixed = recover(find_tool("ffmpeg"), out)
    assert probe_media(str(fixed)).kind == "video"
    with pytest.raises(CaptureError):
        recover(find_tool("ffmpeg"), tmp_path / "no-existe.mkv")


@requires_ffmpeg
def test_capture_api_with_injected_recorder(tmp_path: Path) -> None:
    def factory(output: Path, _body: CaptureStartIn) -> Recorder:
        return Recorder(build_record_args(find_tool("ffmpeg"), output, inputs=TEST_SOURCE))

    client = TestClient(
        create_app(TOKEN, recorder_factory=factory),
        base_url="http://127.0.0.1:8000",
        headers=AUTH,
    )
    client.post("/v1/projects", json={"folder": str(tmp_path / "p"), "name": "cap"})
    started = client.post("/v1/captures", json={"fps": 15})
    assert started.status_code == 201
    capture_id = started.json()["id"]
    assert client.post("/v1/captures", json={}).status_code == 409  # solo una a la vez
    time.sleep(1.2)
    media = client.post(f"/v1/captures/{capture_id}/stop")
    assert media.status_code == 200, media.text
    assert media.json()["kind"] == "video"
    assert client.post(f"/v1/captures/{capture_id}/stop").status_code == 404
    assert client.post("/v1/captures", json={"fps": 999}).status_code == 422


# ---------------------------------------------------------------------------- RTMP
def test_rtmp_validation_redaction_and_args() -> None:
    url = "rtmp://live.example.com/app/CLAVE-SECRETA"
    assert validate_url(url).hostname == "live.example.com"
    assert "CLAVE-SECRETA" not in redact(url)
    assert redact("http://x") == "<url no válida>"
    args = build_stream_args("ffmpeg", Path("a.mp4"), url, video_kbps=3000)
    assert args[-1] == url
    assert args[args.index("-f") + 1] == "flv"
    for bad in (
        "http://x/y",
        "rtmp://",
        "rtmp://h/a b",
        "file:///etc/passwd",
        "rtmp://h/" + "x" * 3000,
    ):
        with pytest.raises(CaptureError):
            validate_url(bad)
    with pytest.raises(CaptureError):
        build_stream_args("ffmpeg", Path("a.mp4"), url, video_kbps=10)
