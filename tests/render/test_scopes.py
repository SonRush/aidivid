"""Osciloscopios (F-10): se calculan sobre el fotograma renderizado, con correcciones incluidas."""

from __future__ import annotations

import struct
from pathlib import Path

import pytest
from tests.ai.test_ai_api import _client, _project
from tests.conftest import requires_ffmpeg


def _scope(client: object, kind: str, frame: int = 10) -> bytes:
    response = client.get("/v1/scopes", params={"kind": kind, "frame": frame})  # type: ignore[attr-defined]
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "image/png"
    assert response.content[1:4] == b"PNG"
    return bytes(response.content)


@requires_ffmpeg
@pytest.mark.parametrize("kind", ["waveform", "vectorscope", "histogram"])
def test_each_scope_renders_a_non_empty_png(kind: str, tmp_path: Path, sample_video: Path) -> None:
    client = _client()
    _project(client, tmp_path, sample_video)
    image = _scope(client, kind)
    assert struct.unpack(">I", image[16:20])[0] > 100  # ancho de la cabecera IHDR
    assert len(image) > 2000  # un PNG todo negro pesa muy poco: aquí hay trazo


@requires_ffmpeg
def test_scope_reflects_the_edit_not_the_source(tmp_path: Path, sample_video: Path) -> None:
    client = _client()
    media = _project(client, tmp_path, sample_video)
    del media
    before = _scope(client, "waveform")
    ok = client.post(
        "/v1/commands",
        json={"op": "set_clip_effects", "args": {"clip_id": "c1", "effects": [
            {"type": "brightness_contrast", "params": {"brightness": 0.5, "contrast": 1.0}}]}},
    )  # fmt: skip
    assert ok.status_code == 200
    after = _scope(client, "waveform")
    assert before != after  # el trazo cambió con el brillo


@requires_ffmpeg
def test_scope_rejects_bad_input(tmp_path: Path, sample_video: Path) -> None:
    client = _client()
    assert client.get("/v1/scopes", params={"kind": "waveform"}).status_code == 409  # sin proyecto
    _project(client, tmp_path, sample_video)
    assert client.get("/v1/scopes", params={"kind": "raro"}).status_code == 422
    assert client.get("/v1/scopes", params={"kind": "waveform", "frame": 99999}).status_code == 422
