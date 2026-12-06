"""F-01, F-02 (parte) y contrato: API real con ffmpeg y medios generados."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml
from fastapi.testclient import TestClient

from aidivid.server.app import create_app
from tests.conftest import requires_ffmpeg

TOKEN = "t" * 43
AUTH = {"Authorization": f"Bearer {TOKEN}"}
ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app(TOKEN), base_url="http://127.0.0.1:8000", headers=AUTH)


@pytest.fixture
def project(client: TestClient, tmp_path: Path) -> Path:
    folder = tmp_path / "proyecto"
    response = client.post("/v1/projects", json={"folder": str(folder), "name": "Demo"})
    assert response.status_code == 201
    return folder


def test_no_project_yields_409(client: TestClient) -> None:
    assert client.get("/v1/media").status_code == 409
    assert client.post("/v1/projects/current/save").status_code == 409


def test_create_open_save_roundtrip(client: TestClient, project: Path) -> None:
    assert client.post("/v1/projects/current/save").status_code == 204
    reopened = client.post("/v1/projects/open", json={"folder": str(project)})
    assert reopened.status_code == 200
    assert reopened.json()["name"] == "Demo"
    assert reopened.json()["schema_version"] == 1


def test_create_twice_and_open_missing(client: TestClient, project: Path, tmp_path: Path) -> None:
    again = client.post("/v1/projects", json={"folder": str(project), "name": "Otra"})
    assert again.status_code == 422
    assert again.headers["content-type"].startswith("application/problem+json")
    missing = client.post("/v1/projects/open", json={"folder": str(tmp_path / "nada")})
    assert missing.status_code == 422


@pytest.mark.parametrize(
    "body", [{}, {"folder": "", "name": "x"}, {"folder": "x", "name": "y", "extra": 1}]
)
def test_invalid_bodies_are_422_problem(client: TestClient, body: dict[str, Any]) -> None:
    response = client.post("/v1/projects", json=body)
    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")


@requires_ffmpeg
def test_import_list_thumbnail_and_persistence(
    client: TestClient, project: Path, sample_video: Path
) -> None:
    imported = client.post("/v1/media", json={"path": str(sample_video)})
    assert imported.status_code == 201
    media = imported.json()
    assert (media["kind"], media["width"], media["height"]) == ("video", 320, 240)
    assert media["video_codec"] == "h264"
    assert client.get("/v1/media").json() == [media]

    thumb = client.get(f"/v1/media/{media['id']}/thumbnail")
    assert thumb.status_code == 200
    assert thumb.headers["content-type"] == "image/jpeg"
    assert thumb.content[:3] == b"\xff\xd8\xff"

    # persistencia: reabrir el proyecto conserva el medio
    client.post("/v1/projects/open", json={"folder": str(project)})
    assert [m["id"] for m in client.get("/v1/media").json()] == [media["id"]]


@requires_ffmpeg
def test_import_corrupt_and_hostile_paths_keep_server_alive(
    client: TestClient, project: Path, tmp_path: Path
) -> None:
    bad = tmp_path / "roto.mp4"
    bad.write_bytes(b"basura" * 1000)
    for path in (str(bad), "relativo.mp4", str(tmp_path), str(tmp_path / "no-existe.mp4")):
        response = client.post("/v1/media", json={"path": path})
        assert response.status_code == 422, path
        assert response.headers["content-type"].startswith("application/problem+json")
    assert client.get("/health").status_code == 200
    assert client.get("/v1/media").json() == []


@requires_ffmpeg
def test_stream_supports_range(client: TestClient, project: Path, sample_video: Path) -> None:
    media_id = client.post("/v1/media", json={"path": str(sample_video)}).json()["id"]
    size = sample_video.stat().st_size

    full = client.get(f"/v1/media/{media_id}/stream")
    assert full.status_code == 200
    assert full.headers["accept-ranges"] == "bytes"
    assert len(full.content) == size

    part = client.get(f"/v1/media/{media_id}/stream", headers={"Range": "bytes=0-99"})
    assert part.status_code == 206
    assert part.headers["content-range"] == f"bytes 0-99/{size}"
    assert part.content == full.content[:100]

    too_far = client.get(f"/v1/media/{media_id}/stream", headers={"Range": f"bytes={size + 10}-"})
    assert too_far.status_code == 416


@requires_ffmpeg
def test_cookie_allows_media_reads(client: TestClient, project: Path, sample_video: Path) -> None:
    media_id = client.post("/v1/media", json={"path": str(sample_video)}).json()["id"]
    browser = TestClient(create_app(TOKEN), base_url="http://127.0.0.1:8000")
    assert browser.get("/v1/media/x/stream").status_code == 401
    # misma app: cookie válida sin cabecera Authorization
    app = client.app
    browser = TestClient(app, base_url="http://127.0.0.1:8000")
    assert browser.post("/v1/session", headers=AUTH).status_code == 204
    assert (
        browser.get(f"/v1/media/{media_id}/stream", headers={"Range": "bytes=0-9"}).status_code
        == 206
    )


def test_unknown_media_is_404(client: TestClient, project: Path) -> None:
    assert client.get("/v1/media/no-existe/thumbnail").status_code == 404
    assert client.get("/v1/media/no-existe/stream").status_code == 404


def _norm(path: str) -> str:
    import re  # noqa: PLC0415

    return re.sub(r"\{[^}]+\}", "{}", path)


def test_app_matches_openapi_contract() -> None:
    """Contrato primero: mismas rutas, métodos y operationId que contracts/openapi.yaml."""
    spec = yaml.safe_load((ROOT / "contracts" / "openapi.yaml").read_text(encoding="utf-8"))
    expected = {
        (method.upper(), _norm(path), op["operationId"])
        for path, item in spec["paths"].items()
        for method, op in item.items()
    }
    app = create_app(TOKEN)
    actual = {
        (method, _norm(route.path), route.operation_id)  # type: ignore[attr-defined]
        for route in app.routes
        if getattr(route, "include_in_schema", False) and getattr(route, "operation_id", None)
        for method in route.methods  # type: ignore[attr-defined]
        if method != "HEAD"
    }
    assert actual == expected


@requires_ffmpeg
def test_fuzz_truncated_and_mutated_media_never_crashes(
    client: TestClient, project: Path, sample_video: Path, tmp_path: Path
) -> None:
    """Fase 3: archivos truncados o con bytes alterados dan 422 o se importan, nunca caen."""
    import random  # noqa: PLC0415

    data = sample_video.read_bytes()
    rng = random.Random(1234)  # noqa: S311  # fuzzing reproducible, sin uso criptográfico
    for n in range(12):
        mutated = bytearray(data[: rng.randint(64, len(data))])
        for _ in range(rng.randint(0, 20)):
            mutated[rng.randrange(len(mutated))] = rng.randrange(256)
        victim = tmp_path / f"f{n}.mp4"
        victim.write_bytes(bytes(mutated))
        response = client.post("/v1/media", json={"path": str(victim)})
        assert response.status_code in (201, 422), (n, response.text)
    assert client.get("/health").status_code == 200


@requires_ffmpeg
def test_upload_copies_into_project_media(
    client: TestClient, project: Path, sample_video: Path
) -> None:
    data = sample_video.read_bytes()
    response = client.post(
        "/v1/media/upload",
        params={"name": "mi video.mp4"},
        content=data,
        headers={"Content-Type": "application/octet-stream"},
    )
    assert response.status_code == 201
    assert (project / "media" / "mi video.mp4").read_bytes() == data
    again = client.post("/v1/media/upload", params={"name": "mi video.mp4"}, content=data)
    assert again.status_code == 201
    assert (project / "media" / "mi video-2.mp4").is_file()


def test_upload_rejects_bad_names_and_non_media(client: TestClient, project: Path) -> None:
    for name in ("..", "a/b", "x.", "con*.mp4"):
        response = client.post("/v1/media/upload", params={"name": name}, content=b"x")
        assert response.status_code == 422, name
    bad = client.post("/v1/media/upload", params={"name": "falso.mp4"}, content=b"no es video")
    assert bad.status_code == 422
    assert not (project / "media" / "falso.mp4").exists()


def test_create_project_with_fps(client: TestClient, tmp_path: Path) -> None:
    folder = tmp_path / "fps"
    created = client.post("/v1/projects", json={"folder": str(folder), "name": "F", "fps": "29.97"})
    assert created.status_code == 201
    fps = client.get("/v1/timeline").json()["fps"]
    assert (fps["num"], fps["den"]) == (30000, 1001)
    bad = client.post("/v1/projects", json={"folder": str(tmp_path / "x"), "name": "F", "fps": "7"})
    assert bad.status_code == 422


def test_export_by_simple_name_goes_to_exports_folder(client: TestClient, project: Path) -> None:
    for bad in ("../fuera", "a/b", "con*"):
        response = client.post("/v1/exports", json={"profile": "mp4-h264", "output": bad})
        assert response.status_code == 422, bad
