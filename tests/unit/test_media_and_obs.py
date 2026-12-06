from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest

from aidivid.media.probe import MediaError, fingerprint, probe_media, safe_media_path
from aidivid.media.thumbs import ensure_thumbnail
from aidivid.obs import default_log_dir, log_event, setup_logging
from tests.conftest import requires_ffmpeg


@pytest.mark.parametrize("raw", ["", "relativo/a.mp4", "a\x00b"])
def test_safe_path_rejects_bad_input(raw: str) -> None:
    with pytest.raises(MediaError):
        safe_media_path(raw)


def test_safe_path_rejects_missing_and_dirs(tmp_path: Path) -> None:
    with pytest.raises(MediaError):
        safe_media_path(str(tmp_path / "no-existe.mp4"))
    with pytest.raises(MediaError, match="archivo regular"):
        safe_media_path(str(tmp_path))


def test_fingerprint_is_sha256(tmp_path: Path) -> None:
    f = tmp_path / "a.bin"
    f.write_bytes(b"hola")
    assert fingerprint(f) == (
        "sha256:b221d9dbb083a7f33428d7c2a3c3198ae925614d70210e28716ccaa7cd4ddb79"
    )


@requires_ffmpeg
def test_probe_video(sample_video: Path) -> None:
    ref = probe_media(str(sample_video))
    assert (ref.kind, ref.width, ref.height) == ("video", 320, 240)
    assert ref.video_codec == "h264"
    assert ref.audio_codec == "aac"
    assert ref.duration_s is not None
    assert 1.5 < ref.duration_s < 2.5
    assert ref.fingerprint.startswith("sha256:")


@requires_ffmpeg
def test_probe_audio_and_thumbnail_rules(sample_audio: Path, tmp_path: Path) -> None:
    ref = probe_media(str(sample_audio))
    assert ref.kind == "audio"
    with pytest.raises(MediaError, match="audio"):
        ensure_thumbnail(tmp_path, ref)


@requires_ffmpeg
def test_probe_corrupt_file(tmp_path: Path) -> None:
    bad = tmp_path / "roto.mp4"
    bad.write_bytes(b"esto no es un video" * 100)
    with pytest.raises(MediaError):
        probe_media(str(bad))


@requires_ffmpeg
def test_thumbnail_generated_and_cached(sample_video: Path, tmp_path: Path) -> None:
    ref = probe_media(str(sample_video))
    first = ensure_thumbnail(tmp_path, ref)
    assert first.read_bytes()[:3] == b"\xff\xd8\xff"
    assert ensure_thumbnail(tmp_path, ref) == first


def test_json_log_has_no_free_text_paths(tmp_path: Path) -> None:
    setup_logging(tmp_path)
    log_event("media.imported", media_id="abc", kind="video")
    for handler in logging.getLogger("aidivid").handlers:
        handler.flush()
    line = (tmp_path / "aidivid.log").read_text(encoding="utf-8").splitlines()[-1]
    record = json.loads(line)
    assert record["event"] == "media.imported"
    assert record["media_id"] == "abc"
    assert set(record) == {"ts", "level", "event", "media_id", "kind"}


def test_default_log_dir_override(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("AIDIVID_LOG_DIR", str(tmp_path))
    assert default_log_dir() == tmp_path


@requires_ffmpeg
def test_probe_rejects_image_without_dimensions(tmp_path: Path) -> None:
    bad = tmp_path / "vacia.png"
    bad.write_bytes(b"x")  # ffprobe lo da por una imagen de 0x0
    with pytest.raises(MediaError, match="dañad"):
        probe_media(str(bad))
