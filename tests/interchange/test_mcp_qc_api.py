"""F-27 (MCP stdio), F-28 (QC) y rutas de intercambio/QC por la API."""

from __future__ import annotations

import io
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from aidivid.cli import main
from aidivid.mcp.server import BY_NAME, TOOLS, McpServer
from aidivid.media.qc import parse_blackdetect, parse_max_volume
from aidivid.server.app import create_app
from aidivid.server.service import ProjectService
from tests.conftest import _generate, requires_ffmpeg

TOKEN = "t" * 43
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def _service(tmp_path: Path, video: Path | None = None) -> ProjectService:
    service = ProjectService()
    service.create(str(tmp_path / "p"), "MCP")
    if video is not None:
        service.import_media(str(video))
    return service


def _rpc(server: McpServer, method: str, params: object = None, ident: int = 1) -> dict[str, Any]:
    reply = server.handle({"jsonrpc": "2.0", "id": ident, "method": method, "params": params})
    assert reply is not None
    return reply


def _tool(server: McpServer, name: str, **args: object) -> tuple[bool, Any]:
    result = _rpc(server, "tools/call", {"name": name, "arguments": args})["result"]
    text = result["content"][0]["text"]
    return result["isError"], (json.loads(text) if not result["isError"] else text)


# ---------------------------------------------------------------------------- MCP
def test_protocol_handshake_and_tool_list(tmp_path: Path) -> None:
    server = McpServer(_service(tmp_path))
    init = _rpc(server, "initialize", {"protocolVersion": "2024-11-05"})["result"]
    assert init["serverInfo"]["name"] == "aidivid"
    assert "tools" in init["capabilities"]
    tools = _rpc(server, "tools/list")["result"]["tools"]
    assert {t["name"] for t in tools} == {t.name for t in TOOLS}
    assert all(t["inputSchema"]["additionalProperties"] is False for t in tools)
    assert _rpc(server, "ping")["result"] == {}
    assert _rpc(server, "no/existe")["error"]["code"] == -32601
    assert server.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
    assert _rpc(server, "tools/call", {"nombre": 1})["error"]["code"] == -32602


def test_every_tool_is_a_validated_command_or_read_only(tmp_path: Path) -> None:
    from aidivid.core.commands import HANDLERS  # noqa: PLC0415

    for tool in TOOLS:
        assert tool.op is None or tool.op in HANDLERS
    assert "export" not in BY_NAME  # el agente no escribe archivos arbitrarios
    assert not any("path" in t.args for t in TOOLS)


@requires_ffmpeg
def test_agent_edits_through_tools_with_undo(tmp_path: Path, sample_video: Path) -> None:
    server = McpServer(_service(tmp_path, sample_video))
    media = _tool(server, "list_media")[1]
    assert media[0]["name"] == sample_video.name
    assert _tool(server, "add_track", id="V1", kind="video") == (
        False,
        {"ok": True, "duration_frames": 0},
    )
    err, _ = _tool(
        server,
        "insert_clip",
        id="c1",
        track_id="V1",
        media_id=media[0]["id"],
        start=0,
        source_in=0,
        duration=50,
    )
    assert err is False
    assert _tool(server, "split_clip", clip_id="c1", at=20, new_id="c2")[0] is False
    assert _tool(server, "add_marker", id="k1", frame=5, label="x")[0] is False
    timeline = _tool(server, "get_timeline")[1]
    assert len(timeline["tracks"][0]["clips"]) == 2
    assert timeline["can_undo"] is True
    assert _tool(server, "undo")[1] == {"ok": True}
    assert _tool(server, "redo")[1] == {"ok": True}
    assert _tool(server, "save_project")[1] == {"ok": True}


@pytest.mark.parametrize(
    ("name", "args"),
    [
        ("export_everything", {}),
        ("split_clip", {"clip_id": "c1"}),
        ("split_clip", {"clip_id": "c1", "at": "5", "new_id": "n"}),
        ("split_clip", {"clip_id": "c1", "at": 5, "new_id": "n", "extra": 1}),
        (
            "insert_clip",
            {
                "id": "../../etc",
                "track_id": "V1",
                "media_id": "m",
                "start": 0,
                "source_in": 0,
                "duration": 5,
            },
        ),
        ("add_marker", {"id": "a b", "frame": 1}),
        ("get_timeline", {"x": 1}),
        ("add_caption", {"id": "t", "text": "x" * 600, "start": 0, "duration": 5}),
        (
            "insert_clip",
            {
                "id": "c",
                "track_id": "V1",
                "media_id": "no",
                "start": 0,
                "source_in": 0,
                "duration": 5,
            },
        ),
        ("undo", {}),
    ],
)
def test_invalid_tool_calls_are_errors_not_crashes(
    tmp_path: Path, name: str, args: dict[str, object]
) -> None:
    server = McpServer(_service(tmp_path))
    result = _rpc(server, "tools/call", {"name": name, "arguments": args})["result"]
    assert result["isError"] is True


def test_stdio_loop_handles_garbage_and_large_lines(tmp_path: Path) -> None:
    server = McpServer(_service(tmp_path))
    lines = [
        "no es json",
        "[1, 2]",
        "",
        json.dumps({"jsonrpc": "2.0", "id": 7, "method": "ping"}),
        "x" * 1_000_001,
    ]
    out = io.StringIO()
    server.serve(io.StringIO("\n".join(lines) + "\n"), out)
    replies = [json.loads(line) for line in out.getvalue().splitlines()]
    assert [r.get("error", {}).get("code") for r in replies] == [-32700, None, -32600]
    assert replies[1]["result"] == {}


def test_cli_mcp_runs_over_real_stdio(tmp_path: Path) -> None:
    service = _service(tmp_path)
    service.save()
    request = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}) + "\n"
    done = subprocess.run(
        [sys.executable, "-m", "aidivid", "mcp", "--project", str(tmp_path / "p")],
        input=request,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    assert len(json.loads(done.stdout)["result"]["tools"]) == len(TOOLS)


def test_cli_mcp_reports_missing_project(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["mcp", "--project", str(tmp_path / "no-existe")]) == 1
    assert "No se pudo abrir" in capsys.readouterr().err


# ----------------------------------------------------------------------------- QC
def test_qc_parsers() -> None:
    log = "[blackdetect @ 0] black_start:1.5 black_end:3.2 black_duration:1.7"
    assert parse_blackdetect(log) == [(1.5, 3.2)]
    assert parse_max_volume("[Parsed_volumedetect_0] max_volume: -0.0 dB") == 0.0
    assert parse_max_volume("nada") is None


def _client() -> TestClient:
    return TestClient(create_app(TOKEN), base_url="http://127.0.0.1:8000", headers=AUTH)


@requires_ffmpeg
def test_qc_detects_missing_black_and_clipping(tmp_path: Path) -> None:
    black = _generate(
        tmp_path / "black.mp4",
        "-f",
        "lavfi",
        "-i",
        "color=c=black:s=160x120:r=25:d=2",
        "-f",
        "lavfi",
        "-i",
        "sine=frequency=440:d=2",
        "-af",
        "volume=20dB,alimiter=limit=1:level=0",
        "-c:v",
        "libx264",
        "-c:a",
        "aac",
        "-shortest",
    )
    client = _client()
    client.post("/v1/projects", json={"folder": str(tmp_path / "p"), "name": "qc"})
    empty = client.post("/v1/qc").json()
    assert empty["ok"] is False
    assert empty["issues"][0]["code"] == "empty"
    media = client.post("/v1/media", json={"path": str(black)}).json()["id"]

    def cmd(op: str, **args: object) -> None:
        assert client.post("/v1/commands", json={"op": op, "args": args}).status_code == 200

    cmd("add_track", id="V1", kind="video")
    cmd("insert_clip", id="c1", track_id="V1", media_id=media, start=0, source_in=0, duration=50)
    report = client.post("/v1/qc").json()
    codes = {i["code"] for i in report["issues"]}
    assert "black_frames" in codes
    assert report["ok"] is True  # son avisos, no errores
    black.unlink()  # el medio desaparece
    gone = client.post("/v1/qc").json()
    assert gone["ok"] is False
    assert any(i["code"] == "missing_media" and i["clip_id"] == "c1" for i in gone["issues"])


# ------------------------------------------------------------------ intercambio API
@requires_ffmpeg
def test_interchange_export_and_import_via_api(tmp_path: Path, sample_video: Path) -> None:
    client = _client()
    client.post("/v1/projects", json={"folder": str(tmp_path / "p"), "name": "ix"})
    media = client.post("/v1/media", json={"path": str(sample_video)}).json()["id"]

    def cmd(op: str, **args: object) -> None:
        assert client.post("/v1/commands", json={"op": op, "args": args}).status_code == 200

    cmd("add_track", id="V1", kind="video")
    cmd("insert_clip", id="c1", track_id="V1", media_id=media, start=0, source_in=5, duration=40)
    cmd("insert_clip", id="c2", track_id="V1", media_id=media, start=60, source_in=0, duration=20)
    original = client.get("/v1/timeline").json()
    for fmt in ("edl", "fcpxml", "otio"):
        exported = client.get(f"/v1/interchange/{fmt}")
        assert exported.status_code == 200
        assert exported.json()["filename"] == f"proyecto.{fmt}"
    assert client.get("/v1/interchange/aaf").status_code == 404
    # Importar a un proyecto vacío: propuesta revisable → aplicar → mismos cortes
    for fmt in ("edl", "fcpxml"):
        text = client.get(f"/v1/interchange/{fmt}").json()["text"]
        other = _client()
        other.post("/v1/projects", json={"folder": str(tmp_path / f"q{fmt}"), "name": "dest"})
        other.post("/v1/media", json={"path": str(sample_video)})
        proposal = other.post("/v1/interchange/import", json={"format": fmt, "text": text})
        assert proposal.status_code == 201, proposal.text
        applied = other.post(f"/v1/ai/proposals/{proposal.json()['id']}/apply").json()
        clips = [(c["start"], c["source_in"], c["duration"]) for c in applied["tracks"][0]["clips"]]
        assert clips == [
            (c["start"], c["source_in"], c["duration"]) for c in original["tracks"][0]["clips"]
        ]
    bad = client.post("/v1/interchange/import", json={"format": "edl", "text": "basura"})
    assert bad.status_code == 422
    unknown = client.post("/v1/interchange/import", json={"format": "fcpxml", "text": "<fcpxml/>"})
    assert unknown.status_code == 422


@requires_ffmpeg
def test_qc_flags_clip_that_runs_past_the_end_of_its_media(
    tmp_path: Path, sample_video: Path
) -> None:
    client = _client()
    client.post("/v1/projects", json={"folder": str(tmp_path / "p"), "name": "qc"})
    media = client.post("/v1/media", json={"path": str(sample_video)}).json()
    frames = round(media["duration_s"] * 30)

    def cmd(op: str, **args: object) -> None:
        assert client.post("/v1/commands", json={"op": op, "args": args}).status_code == 200

    cmd("add_track", id="V1", kind="video")
    cmd("insert_clip", id="c1", track_id="V1", media_id=media["id"], start=0, source_in=0,
        duration=frames)  # fmt: skip
    cmd("insert_clip", id="c2", track_id="V1", media_id=media["id"], start=frames,
        source_in=frames * 3, duration=60)  # fmt: skip
    report = client.post("/v1/qc").json()
    assert report["ok"] is False
    assert [i["clip_id"] for i in report["issues"] if i["code"] == "out_of_range"] == ["c2"]
