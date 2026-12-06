"""Separación de pistas: con Demucs real solo si el modelo está descargado."""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
from pathlib import Path

import pytest

from aidivid.ai.providers import AIUnavailableError
from aidivid.ai.stems import StemSeparator

ROOT = Path(__file__).resolve().parents[2]
MODEL = ROOT / "models/demucs"
FFMPEG = shutil.which("ffmpeg")
HAVE = importlib.util.find_spec("demucs") is not None


def test_missing_model_is_domain_error(tmp_path: Path) -> None:
    if not HAVE:
        pytest.skip("sin extra stems")
    with pytest.raises(AIUnavailableError):
        StemSeparator("ffmpeg", tmp_path / "no-existe")


@pytest.mark.skipif(not (HAVE and FFMPEG and MODEL.is_dir()), reason="sin demucs/modelo/ffmpeg")
def test_separates_four_stems(tmp_path: Path) -> None:
    assert FFMPEG
    src = tmp_path / "mix.wav"
    subprocess.run(
        [FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=220:d=5", "-f", "lavfi",
         "-i", "anoisesrc=d=5:c=pink:a=0.05", "-filter_complex", "amix=inputs=2", str(src)],
        check=True, timeout=60,
    )  # fmt: skip
    stems = StemSeparator(FFMPEG, MODEL).separate(src, tmp_path / "out")
    assert set(stems) == {"drums", "bass", "other", "vocals"}
    assert all(p.stat().st_size > 100_000 for p in stems.values())


@pytest.mark.skipif(not (HAVE and FFMPEG and MODEL.is_dir()), reason="sin demucs/modelo/ffmpeg")
def test_voice_and_rest_and_replace_audio(tmp_path: Path) -> None:
    assert FFMPEG
    from aidivid.ai.stems import replace_audio  # noqa: PLC0415

    video = tmp_path / "v.mp4"
    subprocess.run(
        [FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=160x120:rate=10:d=4",
         "-f", "lavfi", "-i", "sine=f=220:d=4", "-c:v", "libx264", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-shortest", str(video)],
        check=True, timeout=60,
    )  # fmt: skip
    parts = StemSeparator(FFMPEG, MODEL).separate(video, tmp_path / "o", voice_and_rest=True)
    assert set(parts) == {"vocals", "rest"}
    out = replace_audio(FFMPEG, video, parts["rest"], tmp_path / "sin-voz.mp4")
    probe = subprocess.run(
        [FFMPEG, "-hide_banner", "-i", str(out)], capture_output=True, text=True, timeout=30,
        check=False,
    )  # fmt: skip
    assert "Video:" in probe.stderr
    assert "Audio:" in probe.stderr
