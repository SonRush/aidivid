"""Rutas de herramientas de IA con implementaciones falsas (sin modelos ni red)."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from aidivid.ai.providers import AIUnavailableError
from aidivid.ai.toolbox import AITools
from aidivid.media.tools import find_tool
from aidivid.server.app import create_app
from tests.conftest import requires_ffmpeg

TOKEN = "t" * 43
AUTH = {"Authorization": f"Bearer {TOKEN}"}


class FakeSearch:
    def find(self, source: Path, query: str, k: int, every_s: float) -> list[tuple[float, float]]:
        if query == "falla":
            raise AIUnavailableError("sin fotogramas")
        return [(4.0, 0.9), (2.0, 0.5)][:k]


class FakeStems:
    def separate(
        self, source: Path, out_dir: Path, *, voice_and_rest: bool = False
    ) -> dict[str, Path]:
        names = ("vocals", "rest") if voice_and_rest else ("drums", "vocals")
        paths = {name: out_dir / f"{name}.wav" for name in names}
        for p in paths.values():  # audio real, para poder pegarlo al video
            subprocess.run(
                [find_tool("ffmpeg"), "-v", "error", "-y", "-f", "lavfi", "-i", "sine=d=1", str(p)],
                check=True, timeout=60,
            )  # fmt: skip
        return paths


class FakeCut:
    def remove(self, source: Path, output: Path) -> Path:
        output.write_bytes(b"png")
        return output


class FakeVoice:
    def synthesize(self, text: str, output: Path) -> Path:
        output.write_bytes(b"wav")
        return output


def _client(tools: AITools | None) -> TestClient:
    app = create_app(TOKEN, tools=tools)
    return TestClient(app, base_url="http://127.0.0.1:8000", headers=AUTH)


def _project(client: TestClient, tmp_path: Path) -> Path:
    folder = tmp_path / "p"
    assert client.post("/v1/projects", json={"folder": str(folder), "name": "D"}).status_code == 201
    return folder


def test_status_reports_loaded_tools() -> None:
    full = AITools(searcher=FakeSearch(), stems=FakeStems(), matting=FakeCut(), speech=FakeVoice())
    body = _client(full).get("/v1/ai/status").json()
    assert all(body[k] for k in ("visual_search", "stems", "background_removal", "speech"))
    empty = _client(None).get("/v1/ai/status").json()
    assert not any(empty[k] for k in ("visual_search", "stems", "background_removal", "speech"))


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("/v1/ai/visual-search", {"media_id": "x", "query": "perro"}),
        ("/v1/ai/stems", {"media_id": "x"}),
        ("/v1/ai/background-removal", {"media_id": "x"}),
        ("/v1/ai/speech", {"text": "hola"}),
    ],
)
def test_without_models_is_503(path: str, body: dict[str, str]) -> None:
    assert _client(None).post(path, json=body).status_code == 503


def test_speech_writes_inside_project(tmp_path: Path) -> None:
    client = _client(AITools(speech=FakeVoice()))
    folder = _project(client, tmp_path)
    response = client.post("/v1/ai/speech", json={"text": "hola"})
    assert response.status_code == 201
    out = Path(response.json()["files"][0])
    assert out.parent == folder / "ai-output"
    assert out.read_bytes() == b"wav"


def test_speech_rejects_bad_body(tmp_path: Path) -> None:
    client = _client(AITools(speech=FakeVoice()))
    _project(client, tmp_path)
    assert client.post("/v1/ai/speech", json={"text": ""}).status_code == 422
    assert client.post("/v1/ai/speech", json={"text": "a", "path": "C:/x"}).status_code == 422


@requires_ffmpeg
def test_media_tools(tmp_path: Path, sample_video: Path) -> None:
    tools = AITools(searcher=FakeSearch(), stems=FakeStems(), matting=FakeCut())
    client = _client(tools)
    folder = _project(client, tmp_path)
    media = client.post("/v1/media", json={"path": str(sample_video)}).json()["id"]
    hits = client.post("/v1/ai/visual-search", json={"media_id": media, "query": "a", "k": 1})
    assert hits.json() == {"hits": [{"seconds": 4.0, "score": 0.9}]}
    bad = client.post("/v1/ai/visual-search", json={"media_id": media, "query": "falla"})
    assert bad.status_code == 422
    stems = client.post("/v1/ai/stems", json={"media_id": media}).json()["files"]
    names = [Path(p).name for p in stems]
    assert len(stems) == 4  # voz, otros y los dos videos (solo voz / sin voz)
    assert any(n.endswith("-solo-voz.mp4") for n in names)
    assert any(n.endswith("-sin-voz.mp4") for n in names)
    assert all(Path(p).is_relative_to(folder / "ai-output") for p in stems)
    refused = client.post("/v1/ai/background-removal", json={"media_id": media})
    assert refused.status_code == 422  # un video no es una imagen
    picture = tmp_path / "foto.png"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=red:s=64x64:d=1", "-frames:v", "1",
         str(picture)], check=True)  # fmt: skip
    image = client.post("/v1/media", json={"path": str(picture)}).json()["id"]
    cut = client.post("/v1/ai/background-removal", json={"media_id": image}).json()["files"]
    assert Path(cut[0]).suffix == ".png"
    assert client.post("/v1/ai/stems", json={"media_id": "nope"}).status_code == 404


def test_load_tools_with_empty_folder_loads_nothing(tmp_path: Path) -> None:
    from aidivid.ai.toolbox import load_tools  # noqa: PLC0415

    tools, notes = load_tools(tmp_path, None)
    assert tools == AITools()
    assert any("ffmpeg" in n for n in notes)
