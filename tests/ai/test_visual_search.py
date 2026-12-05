"""Búsqueda visual: unitaria siempre; con CLIP real solo si está descargado."""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from aidivid.ai.providers import AIUnavailableError
from aidivid.ai.visual_search import SIZE, ClipSearcher, frames_to_tensor

ROOT = Path(__file__).resolve().parents[2]
CLIP = ROOT / "models/clip-vit-b32/open_clip_model.safetensors"
FFMPEG = shutil.which("ffmpeg")


def test_frames_to_tensor_validates_and_normalizes() -> None:
    tensor = frames_to_tensor(bytes(2 * SIZE * SIZE * 3), 2)
    assert tensor.shape == (2, 3, SIZE, SIZE)
    assert tensor.dtype == np.float32
    for bad in (b"x", b""):
        with pytest.raises(AIUnavailableError):
            frames_to_tensor(bad, 2)


def test_missing_model_is_domain_error(tmp_path: Path) -> None:
    if importlib.util.find_spec("open_clip") is None:
        pytest.skip("sin extra vision")
    with pytest.raises(AIUnavailableError):
        ClipSearcher("ffmpeg", tmp_path / "no.safetensors")


@pytest.mark.skipif(
    FFMPEG is None or not CLIP.is_file() or importlib.util.find_spec("open_clip") is None,
    reason="sin ffmpeg/CLIP/open_clip",
)
def test_text_search_finds_the_right_scene(tmp_path: Path) -> None:
    assert FFMPEG
    video = tmp_path / "v.mkv"
    scenes = "color=c=red:s=320x240:d=4[a];color=c=blue:s=320x240:d=4[b];[a][b]concat=n=2:v=1[v]"
    subprocess.run(
        [FFMPEG, "-v", "error", "-y", "-filter_complex", scenes, "-map", "[v]",
         "-c:v", "libx264", "-t", "8", str(video)],
        check=True, timeout=60,
    )  # fmt: skip
    searcher = ClipSearcher(FFMPEG, CLIP)
    index = searcher.index_video(video, every_s=2.0)
    assert len(index.seconds) == 4
    assert searcher.search("a plain red screen", index, k=1)[0].seconds < 4
    assert searcher.search("a plain blue screen", index, k=1)[0].seconds >= 4
    with pytest.raises(AIUnavailableError):
        searcher.search(" ", index)
