"""Rampa de velocidad: escalones consecutivos con velocidad creciente y ripple del resto."""

from __future__ import annotations

from itertools import pairwise

import pytest

from aidivid.core.commands import Command
from aidivid.core.errors import AIDividError
from aidivid.core.timeline import Clip, Timeline, Track


def _tl() -> Timeline:
    clips = (Clip("c1", "m1", 0, 0, 300), Clip("c2", "m2", 300, 0, 60))
    return Timeline(fps=(30, 1), tracks=(Track("V1", "video", clips),))


def _ramp(**args: object) -> Timeline:
    base = {"clip_id": "c1", "from_speed": 1.0, "to_speed": 4.0, "steps": 6}
    return Command("speed_ramp", {**base, **args}).apply(_tl())


def test_ramp_speeds_up_in_steps_and_keeps_every_source_frame() -> None:
    tl = _ramp()
    parts = [c for c in tl.tracks[0].clips if c.id.startswith("c1-r")]
    assert len(parts) == 6
    speeds = [c.speed for c in parts]
    assert speeds == sorted(speeds)
    assert 1.0 < speeds[0] < speeds[-1] < 4.0
    assert parts[0].source_in == 0
    covered = sum(c.source_span for c in parts)
    assert abs(covered - 300) <= len(parts)  # redondeo de ±1 fotograma por escalón
    for left, right in pairwise(parts):
        assert right.start == left.end  # sin huecos ni solapes


def test_ramp_shifts_the_following_clips_by_the_duration_change() -> None:
    tl = _ramp()
    parts = [c for c in tl.tracks[0].clips if c.id.startswith("c1-r")]
    after = next(c for c in tl.tracks[0].clips if c.id == "c2")
    assert after.start == parts[-1].end
    assert after.start < 300  # acelerar acorta


def test_slow_ramp_lengthens_the_clip() -> None:
    tl = _ramp(from_speed=1.0, to_speed=0.25)
    assert next(c for c in tl.tracks[0].clips if c.id == "c2").start > 300


@pytest.mark.parametrize(
    "bad", [{"from_speed": 9}, {"to_speed": 0.01}, {"steps": 1}, {"steps": 99}, {"steps": 400}]
)
def test_ramp_rejects_out_of_range_input(bad: dict[str, object]) -> None:
    with pytest.raises(AIDividError):
        _ramp(**bad)
