"""F-14/F-15/F-16 por la API: propuesta → revisión → aplicación transaccional y deshacible."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from aidivid.ai.providers import FakeTranscriber, Segment, Word
from aidivid.server.app import create_app
from tests.conftest import requires_ffmpeg

TOKEN = "t" * 43
AUTH = {"Authorization": f"Bearer {TOKEN}"}


class Scripted:
    def __init__(self, answer: str) -> None:
        self.answer = answer

    def complete(self, system: str, user: str) -> str:
        del system, user
        return self.answer


def _client(**kw: Any) -> TestClient:
    return TestClient(create_app(TOKEN, **kw), base_url="http://127.0.0.1:8000", headers=AUTH)


def _project(client: TestClient, tmp_path: Path, video: Path) -> str:
    assert (
        client.post("/v1/projects", json={"folder": str(tmp_path / "p"), "name": "IA"}).status_code
        == 201
    )
    media: str = client.post("/v1/media", json={"path": str(video)}).json()["id"]

    def cmd(op: str, **args: Any) -> None:
        assert client.post("/v1/commands", json={"op": op, "args": args}).status_code == 200

    cmd("add_track", id="V1", kind="video")
    cmd("insert_clip", id="c1", track_id="V1", media_id=media, start=0, source_in=0, duration=125)
    return media


def _duration(client: TestClient) -> int:
    duration: int = client.get("/v1/timeline").json()["duration"]
    return duration


def test_status_and_unavailable_providers(tmp_path: Path, sample_video: Path) -> None:
    client = _client()
    status = client.get("/v1/ai/status").json()
    assert status["transcriber"] is False
    assert status["llm"] is False
    assert status["device"] in ("cpu", "cuda")
    media = _project(client, tmp_path, sample_video)
    assert client.post("/v1/ai/transcriptions", json={"media_id": media}).status_code == 503
    assert client.post("/v1/ai/filler-proposals", json={"clip_id": "c1"}).status_code == 503
    assert client.post("/v1/ai/copilot", json={"request": "hola"}).status_code == 503
    assert client.get("/v1/ai/proposals/nada").status_code == 404
    assert client.post("/v1/ai/proposals/nada/apply").status_code == 404


@requires_ffmpeg
def test_silence_proposal_review_apply_and_single_undo(
    tmp_path: Path, speech_gaps_video: Path
) -> None:
    client = _client()
    _project(client, tmp_path, speech_gaps_video)
    before = _duration(client)
    response = client.post("/v1/ai/silence-proposals", json={"clip_id": "c1"})
    assert response.status_code == 201, response.text
    proposal = response.json()
    assert proposal["saved_frames"] > 30  # ~2 s de silencio menos el respiro
    assert _duration(client) == before  # proponer no cambia el proyecto
    assert client.get(f"/v1/ai/proposals/{proposal['id']}").json()["id"] == proposal["id"]
    applied = client.post(f"/v1/ai/proposals/{proposal['id']}/apply")
    assert applied.status_code == 200
    assert applied.json()["duration"] == proposal["duration_after"]
    assert client.post("/v1/ai/proposals/" + proposal["id"] + "/apply").status_code == 404
    assert client.post("/v1/undo").status_code == 200  # UN solo deshacer
    assert _duration(client) == before


@requires_ffmpeg
def test_stale_proposal_is_rejected(tmp_path: Path, speech_gaps_video: Path) -> None:
    client = _client()
    _project(client, tmp_path, speech_gaps_video)
    proposal = client.post("/v1/ai/silence-proposals", json={"clip_id": "c1"}).json()
    client.post("/v1/commands", json={"op": "add_marker", "args": {"id": "m1", "frame": 2}})
    assert client.post(f"/v1/ai/proposals/{proposal['id']}/apply").status_code == 409


@requires_ffmpeg
def test_silence_proposal_errors(tmp_path: Path, speech_gaps_video: Path) -> None:
    client = _client()
    _project(client, tmp_path, speech_gaps_video)
    assert client.post("/v1/ai/silence-proposals", json={"clip_id": "no"}).status_code == 422
    bad = client.post("/v1/ai/silence-proposals", json={"clip_id": "c1", "threshold_db": 5})
    assert bad.status_code == 422
    # Sin ningún silencio tan largo no hay nada que proponer
    nothing = client.post("/v1/ai/silence-proposals", json={"clip_id": "c1", "min_silence_s": 30})
    assert nothing.status_code == 422


@requires_ffmpeg
def test_fillers_and_transcription_with_fake_provider(
    tmp_path: Path, speech_gaps_video: Path
) -> None:
    words = (Word("hola", 0.2, 0.6), Word("eh", 1.0, 1.4), Word("mundo", 3.2, 3.8))
    fake = FakeTranscriber([Segment("hola eh mundo", 0.2, 3.8, words)])
    client = _client(transcriber=fake)
    media = _project(client, tmp_path, speech_gaps_video)
    transcript = client.post("/v1/ai/transcriptions", json={"media_id": media}).json()
    assert transcript["srt"].startswith("1\n")
    assert transcript["vtt"].startswith("WEBVTT")
    proposal = client.post("/v1/ai/filler-proposals", json={"clip_id": "c1"})
    assert proposal.status_code == 201
    assert proposal.json()["saved_frames"] >= 5
    assert client.get("/v1/ai/status").json()["transcriber"] is True


def test_copilot_proposal_and_rejection(tmp_path: Path, sample_video: Path) -> None:
    good = json.dumps({"calls": [{"tool": "add_marker", "args": {"frame": 5, "label": "x"}}]})
    client = _client(llm=Scripted(good))
    _project(client, tmp_path, sample_video)
    proposal = client.post("/v1/ai/copilot", json={"request": "marca el frame 5"})
    assert proposal.status_code == 201
    applied = client.post(f"/v1/ai/proposals/{proposal.json()['id']}/apply")
    assert applied.json()["markers"][0]["frame"] == 5

    evil = _client(llm=Scripted('{"calls":[{"tool":"run_shell","args":{"cmd":"calc"}}]}'))
    _project(evil, tmp_path / "otro", sample_video)
    assert evil.post("/v1/ai/copilot", json={"request": "hola"}).status_code == 422
    assert evil.post("/v1/ai/copilot", json={"request": ""}).status_code == 422


@pytest.mark.parametrize("path", ["/v1/ai/status", "/v1/ai/proposals/x"])
def test_ai_routes_require_auth(path: str) -> None:
    anonymous = TestClient(create_app(TOKEN), base_url="http://127.0.0.1:8000")
    assert anonymous.get(path).status_code == 401
