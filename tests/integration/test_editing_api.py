"""F-02, F-03, F-06 por la API: comandos, deshacer, recuperación tras caída y exportación."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from aidivid.server.app import create_app
from tests.conftest import requires_ffmpeg

TOKEN = "t" * 43
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def _client() -> TestClient:
    return TestClient(create_app(TOKEN), base_url="http://127.0.0.1:8000", headers=AUTH)


def cmd(client: TestClient, op: str, **args: Any) -> dict[str, Any]:
    response = client.post("/v1/commands", json={"op": op, "args": args})
    assert response.status_code == 200, response.text
    return response.json()  # type: ignore[no-any-return]


@pytest.fixture
def client() -> TestClient:
    return _client()


@pytest.fixture
def ready(client: TestClient, tmp_path: Path, sample_video: Path) -> tuple[TestClient, Path, str]:
    folder = tmp_path / "p"
    assert (
        client.post("/v1/projects", json={"folder": str(folder), "name": "Demo"}).status_code == 201
    )
    media = client.post("/v1/media", json={"path": str(sample_video)}).json()["id"]
    cmd(client, "add_track", id="V1", kind="video")
    return client, folder, media


@requires_ffmpeg
def test_edit_undo_redo_via_api(ready: tuple[TestClient, Path, str]) -> None:
    client, _, media = ready
    tl = cmd(
        client,
        "insert_clip",
        id="c1",
        track_id="V1",
        media_id=media,
        start=0,
        source_in=0,
        duration=50,
    )
    assert tl["duration"] == 50
    assert tl["can_undo"] is True
    tl = cmd(client, "split_clip", clip_id="c1", at=20, new_id="c2")
    assert [c["id"] for c in tl["tracks"][0]["clips"]] == ["c1", "c2"]
    assert client.post("/v1/undo").json()["tracks"][0]["clips"][0]["duration"] == 50
    assert client.post("/v1/redo").json()["tracks"][0]["clips"][0]["duration"] == 20
    assert client.get("/v1/timeline").json()["can_redo"] is False


@requires_ffmpeg
def test_invalid_commands_are_422_and_do_not_change_state(
    ready: tuple[TestClient, Path, str],
) -> None:
    client, _, media = ready
    cmd(
        client,
        "insert_clip",
        id="c1",
        track_id="V1",
        media_id=media,
        start=0,
        source_in=0,
        duration=50,
    )
    before = client.get("/v1/timeline").json()
    bad = [
        {"op": "insert_clip", "args": {"id": "x", "track_id": "V1", "media_id": "no-existe",
                                       "start": 100, "source_in": 0, "duration": 5}},
        {"op": "split_clip", "args": {"clip_id": "c1", "at": 999, "new_id": "z"}},
        {"op": "desconocida", "args": {}},
        {"op": "move_clip", "args": {"clip_id": "c1", "start": "uno"}},
    ]  # fmt: skip
    for body in bad:
        response = client.post("/v1/commands", json=body)
        assert response.status_code == 422, body
        assert response.headers["content-type"].startswith("application/problem+json")
    assert client.get("/v1/timeline").json() == before
    assert client.post("/v1/redo").status_code == 409


@requires_ffmpeg
def test_transaction_is_atomic_and_single_undo(ready: tuple[TestClient, Path, str]) -> None:
    client, _, media = ready
    cmd(
        client,
        "insert_clip",
        id="c1",
        track_id="V1",
        media_id=media,
        start=0,
        source_in=0,
        duration=60,
    )
    ok = client.post("/v1/commands/transaction", json={"commands": [
        {"op": "split_clip", "args": {"clip_id": "c1", "at": 20, "new_id": "c2"}},
        {"op": "split_clip", "args": {"clip_id": "c2", "at": 40, "new_id": "c3"}},
    ]})  # fmt: skip
    assert len(ok.json()["tracks"][0]["clips"]) == 3
    bad = client.post("/v1/commands/transaction", json={"commands": [
        {"op": "delete_clip", "args": {"clip_id": "c3"}},
        {"op": "delete_clip", "args": {"clip_id": "nada"}},
    ]})  # fmt: skip
    assert bad.status_code == 422
    assert len(client.get("/v1/timeline").json()["tracks"][0]["clips"]) == 3
    assert len(client.post("/v1/undo").json()["tracks"][0]["clips"]) == 1


@requires_ffmpeg
def test_crash_recovery_replays_journal(ready: tuple[TestClient, Path, str]) -> None:
    """NF-05: sin guardar, un proceso nuevo recupera lo editado desde el diario."""
    client, folder, media = ready
    client.post("/v1/projects/current/save")
    cmd(
        client,
        "insert_clip",
        id="c1",
        track_id="V1",
        media_id=media,
        start=0,
        source_in=0,
        duration=50,
    )
    cmd(client, "split_clip", clip_id="c1", at=25, new_id="c2")
    client.post("/v1/undo")
    cmd(client, "add_marker", id="m1", frame=10, label="x")
    # "Caída": un servidor nuevo abre la carpeta sin que se haya vuelto a guardar.
    fresh = _client()
    opened = fresh.post("/v1/projects/open", json={"folder": str(folder)}).json()
    assert opened["recovered_commands"] == 4
    after = fresh.get("/v1/timeline").json()
    assert [c["id"] for c in after["tracks"][0]["clips"]] == ["c1"]
    assert after["markers"][0]["id"] == "m1"
    # Guardar vacía el diario: reabrir ya no recupera nada y el estado se conserva.
    fresh.post("/v1/projects/current/save")
    again = _client().post("/v1/projects/open", json={"folder": str(folder)}).json()
    assert again["recovered_commands"] == 0


@requires_ffmpeg
def test_truncated_journal_line_is_ignored(ready: tuple[TestClient, Path, str]) -> None:
    client, folder, media = ready
    client.post("/v1/projects/current/save")
    cmd(
        client,
        "insert_clip",
        id="c1",
        track_id="V1",
        media_id=media,
        start=0,
        source_in=0,
        duration=50,
    )
    journal = folder / "journal" / "commands.jsonl"
    with journal.open("a", encoding="utf-8") as handle:
        handle.write('{"cmd": {"op": "split_cli')  # escritura cortada por la caída
    opened = _client().post("/v1/projects/open", json={"folder": str(folder)}).json()
    assert opened["recovered_commands"] == 1


@requires_ffmpeg
def test_waveform_and_profiles(ready: tuple[TestClient, Path, str]) -> None:
    client, _, media = ready
    wave = client.get(f"/v1/media/{media}/waveform")
    assert wave.status_code == 200
    assert wave.content[:4] == b"\x89PNG"
    profiles = {p["id"]: p for p in client.get("/v1/export-profiles").json()}
    assert profiles["mp4-h264"]["available"] is True


def _wait(client: TestClient, job_id: str, timeout: float = 60) -> dict[str, Any]:
    deadline = time.time() + timeout
    while time.time() < deadline:
        job = client.get(f"/v1/exports/{job_id}").json()
        if job["status"] in ("done", "failed", "cancelled"):
            return job  # type: ignore[no-any-return]
        time.sleep(0.1)
    raise AssertionError("la exportación no terminó a tiempo")


@requires_ffmpeg
def test_export_end_to_end(ready: tuple[TestClient, Path, str], tmp_path: Path) -> None:
    client, _, media = ready
    cmd(
        client,
        "insert_clip",
        id="c1",
        track_id="V1",
        media_id=media,
        start=0,
        source_in=0,
        duration=50,
    )
    out = tmp_path / "final.mp4"
    created = client.post("/v1/exports", json={"profile": "mp4-h264", "output": str(out)})
    assert created.status_code == 202
    job = _wait(client, created.json()["id"])
    assert job["status"] == "done", job
    assert out.is_file()
    assert job["progress"] == 1.0
    assert abs(job["duration_s"] - 50 / 30) < 0.1  # 50 fotogramas a 30 fps (por defecto)
    # no se pisa un archivo existente sin permiso explícito
    again = client.post("/v1/exports", json={"profile": "mp4-h264", "output": str(out)})
    assert again.status_code == 409


@requires_ffmpeg
def test_export_rejects_bad_requests(ready: tuple[TestClient, Path, str], tmp_path: Path) -> None:
    client, _, media = ready
    assert (
        client.post(
            "/v1/exports", json={"profile": "mp4-h264", "output": str(tmp_path / "a.mp4")}
        ).status_code
        == 422
    )  # timeline vacío
    cmd(
        client,
        "insert_clip",
        id="c1",
        track_id="V1",
        media_id=media,
        start=0,
        source_in=0,
        duration=10,
    )
    cases = [
        {"profile": "inventado", "output": str(tmp_path / "a.mp4")},
        {"profile": "mp4-h264", "output": "../relativo.mp4"},
        {"profile": "mp4-h264", "output": str(tmp_path / "a.mov")},
        {"profile": "mp4-h264", "output": str(tmp_path / "no-existe" / "a.mp4")},
    ]
    for body in cases:
        assert client.post("/v1/exports", json=body).status_code == 422, body
    assert client.get("/v1/exports/no-existe").status_code == 404
    assert client.delete("/v1/exports/no-existe").status_code == 404


@requires_ffmpeg
def test_saved_project_keeps_timeline_as_valid_otio(ready: tuple[TestClient, Path, str]) -> None:
    client, folder, media = ready
    cmd(
        client,
        "insert_clip",
        id="c1",
        track_id="V1",
        media_id=media,
        start=5,
        source_in=3,
        duration=20,
    )
    client.post("/v1/projects/current/save")
    data = json.loads((folder / "project.otio").read_text(encoding="utf-8"))
    assert data["OTIO_SCHEMA"].startswith("Timeline")
    assert not (folder / "journal" / "commands.jsonl").exists()
