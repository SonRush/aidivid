"""Proxies de previsualización (F-05): copia ligera 540p; la exportación no los usa."""

from __future__ import annotations

import time
from pathlib import Path

import pytest
from tests.ai.test_ai_api import _client
from tests.conftest import _generate, requires_ffmpeg

from aidivid.media.probe import probe_media
from aidivid.render.proxy import ensure_proxy, needs_proxy, proxy_path


@pytest.fixture(scope="module")
def big_video(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return _generate(
        tmp_path_factory.mktemp("big") / "grande.mp4",
        "-f", "lavfi", "-i", "testsrc2=size=1920x1080:rate=25:duration=1",
        "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest",
    )  # fmt: skip


@requires_ffmpeg
def test_proxy_is_540p_and_only_for_large_video(
    big_video: Path, sample_video: Path, tmp_path: Path
) -> None:
    big, small = probe_media(str(big_video)), probe_media(str(sample_video))
    assert needs_proxy(big)
    assert not needs_proxy(small)  # 320x240 ya es ligero
    made = ensure_proxy(tmp_path / "cache", big)
    assert made == proxy_path(tmp_path / "cache", big)
    info = probe_media(str(made))
    assert info.height == 540
    assert info.audio_codec is not None
    assert not list((tmp_path / "cache" / "proxies").glob("*.part.mp4"))  # sin restos
    assert ensure_proxy(tmp_path / "cache", big) == made  # segunda vez: reutiliza


@requires_ffmpeg
def test_proxy_api_serves_light_copy_only_when_asked(big_video: Path, tmp_path: Path) -> None:
    client = _client()
    client.post("/v1/projects", json={"folder": str(tmp_path / "p"), "name": "px"})
    media = client.post("/v1/media", json={"path": str(big_video)}).json()["id"]
    assert client.get(f"/v1/media/{media}/proxy").json() == {"status": "missing"}
    assert client.post(f"/v1/media/{media}/proxy").status_code == 202
    for _ in range(100):
        if client.get(f"/v1/media/{media}/proxy").json()["status"] == "ready":
            break
        time.sleep(0.2)
    assert client.get(f"/v1/media/{media}/proxy").json() == {"status": "ready"}
    original = client.get(f"/v1/media/{media}/stream")
    light = client.get(f"/v1/media/{media}/stream", params={"proxy": "true"})
    assert original.status_code == light.status_code == 200
    assert len(light.content) < len(original.content)
    assert len(original.content) == big_video.stat().st_size  # sin proxy sirve el original


@requires_ffmpeg
def test_proxy_unneeded_for_small_media_and_unknown_media(
    sample_video: Path, tmp_path: Path
) -> None:
    client = _client()
    client.post("/v1/projects", json={"folder": str(tmp_path / "p"), "name": "px"})
    media = client.post("/v1/media", json={"path": str(sample_video)}).json()["id"]
    assert client.post(f"/v1/media/{media}/proxy").json() == {"status": "unneeded"}
    assert client.get("/v1/media/no-existe/proxy").status_code == 404
