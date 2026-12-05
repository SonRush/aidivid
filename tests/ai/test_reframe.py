"""F-21: reencuadre 9:16 con recorrido suavizado y recorte real con ffmpeg."""

from __future__ import annotations

import math
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

from aidivid.ai.reframe import (
    MAX_KEYFRAMES,
    Detection,
    coverage,
    reframe_command,
    smooth_path,
    to_keyframes,
)
from aidivid.core.commands import Command, CommandStack
from aidivid.core.effects import EffectError, parse_effect
from aidivid.core.project import Settings
from aidivid.core.timeline import Timeline
from aidivid.media.probe import probe_media
from aidivid.render.export import export
from aidivid.render.plan import build_plan
from aidivid.render.profiles import PROFILES
from tests.conftest import requires_ffmpeg

SRC = (1920, 1080)


def _subject(seconds: float = 10.0, rate: int = 10) -> list[Detection]:
    """Sujeto que se pasea suavemente de un lado a otro, con ruido de detección."""
    out = []
    for n in range(int(seconds * rate)):
        t = n / rate
        jitter = 0.01 * math.sin(n * 7.0)
        out.append(Detection(t, 0.5 + 0.3 * math.sin(t / 2) + jitter))
    return out


def test_smoothing_has_dead_zone() -> None:
    still = [Detection(n / 10, 0.5 + (0.01 if n % 2 else -0.01)) for n in range(20)]
    assert {d.center_x for d in smooth_path(still)} == {0.5 - 0.01}  # no se mueve por el ruido


def test_subject_stays_inside_the_9_16_crop_95_percent() -> None:
    subject = _subject()
    crop = smooth_path(subject, dead_zone=0.02, alpha=0.8)
    assert coverage(subject, crop, (9, 16), SRC) >= 0.95
    assert coverage([], crop, (9, 16), SRC) == 1.0


def test_keyframes_are_bounded_and_ordered() -> None:
    path = smooth_path(_subject(60.0, 25))
    keyframes = to_keyframes(path, (25, 1), 0, 1500)
    assert 2 <= len(keyframes) <= MAX_KEYFRAMES + 1
    frames = [int(k["frame"]) for k in keyframes]  # type: ignore[call-overload]
    assert frames == sorted(set(frames))
    assert "easing" not in keyframes[-1]
    assert to_keyframes(path, (25, 1), 10_000, 10) == []


def test_reframe_effect_validates_through_the_command_system() -> None:
    stack = CommandStack(Timeline(fps=(25, 1)))
    stack.execute(Command("add_track", {"id": "V1", "kind": "video"}))
    stack.execute(Command("insert_clip", {"id": "c1", "track_id": "V1", "media_id": "m",
                                          "start": 0, "source_in": 0, "duration": 100}))  # fmt: skip
    keyframes = to_keyframes(smooth_path(_subject(4.0)), (25, 1), 0, 100)
    stack.execute(reframe_command("c1", keyframes))
    assert stack.timeline.find_clip("c1")[1].effects[0].type == "reframe"
    single = reframe_command("c1", [{"frame": 0, "value": 0.3}])
    assert single.args["effects"][0]["params"]["center_x"] == 0.3
    with pytest.raises(EffectError):
        parse_effect({"type": "reframe", "params": {"center_x": 2}})


@requires_ffmpeg
def test_reframe_renders_different_crops(sample_video: Path, tmp_path: Path) -> None:
    ref = replace(probe_media(str(sample_video)), id="m")
    settings = Settings(frame_rate=(25, 1), resolution=(180, 320), audio_sample_rate=48000)

    def frame(center: float) -> bytes:
        stack = CommandStack(Timeline(fps=(25, 1)))
        stack.execute(Command("add_track", {"id": "V1", "kind": "video"}))
        stack.execute(Command("insert_clip", {"id": "c1", "track_id": "V1", "media_id": "m",
                                              "start": 0, "source_in": 0, "duration": 25}))  # fmt: skip
        stack.execute(reframe_command("c1", [{"frame": 0, "value": center}]))
        plan = build_plan(stack.timeline, settings, {"m": ref})
        out = tmp_path / f"r{center}.mp4"
        export(plan, PROFILES["mp4-h264"], out)
        done = subprocess.run(
            ["ffmpeg", "-v", "error", "-i", str(out), "-frames:v", "1", "-f", "rawvideo",
             "-pix_fmt", "rgb24", "-"],
            capture_output=True, check=True,
        )  # fmt: skip
        assert len(done.stdout) == 180 * 320 * 3
        return done.stdout

    left, right = frame(0.0), frame(1.0)
    diff = sum(abs(a - b) for a, b in zip(left, right, strict=True)) / len(left)
    assert diff > 5  # recortes distintos del mismo vídeo
