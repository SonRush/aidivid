"""La velocidad del clip viaja en la EDL (efecto de movimiento M2) y vuelve al importar."""

from __future__ import annotations

import pytest

from aidivid.core.timeline import Clip, Timeline, Track
from aidivid.interchange.edl import EdlError, parse_edl, timeline_to_edl
from aidivid.interchange.imports import ImportedClip, build_commands

FPS = (30, 1)


def _timeline(speed: float, duration: int) -> Timeline:
    clip = Clip("c1", "m1", 0, 30, duration, speed=speed)
    return Timeline(fps=FPS, tracks=(Track("V1", "video", (clip,)),))


def test_export_writes_source_span_and_motion_effect() -> None:
    text = timeline_to_edl(_timeline(2.0, 60), {"m1": "a.mp4"})
    assert "M2   AMP4     060.0  00:00:01:00" in text
    event = parse_edl(text, FPS)[0]
    assert (event.source_out - event.source_in, event.duration, event.speed) == (120, 60, 2.0)


def test_import_restores_the_speed_through_insert_clip() -> None:
    event = parse_edl(timeline_to_edl(_timeline(0.5, 60), {"m1": "a.mp4"}), FPS)[0]
    clip = ImportedClip(
        "V1", "video", "A", event.start, event.source_in, event.duration, event.speed
    )
    empty = Timeline(fps=FPS, tracks=(Track("V1", "video", ()),))
    tl = empty
    for command in build_commands(empty, [clip], {"A": "m1"}):
        tl = command.apply(tl)
    got = tl.tracks[0].clips[0]
    assert (got.speed, got.duration, got.source_span) == (0.5, 60, 30)


def test_inconsistent_durations_without_motion_are_still_rejected() -> None:
    bad = "TITLE: X\nFCM: NON-DROP FRAME\n\n001  A        V     C        00:00:00:00 00:00:05:00 00:00:00:00 00:00:01:00\n"
    with pytest.raises(EdlError):
        parse_edl(bad, FPS)
