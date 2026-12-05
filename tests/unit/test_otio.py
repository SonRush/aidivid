from __future__ import annotations

import pytest

from aidivid.core.commands import Command, CommandStack
from aidivid.core.errors import ProjectError
from aidivid.core.timeline import Timeline
from aidivid.interchange.otio import otio_to_timeline, timeline_to_otio


def _timeline() -> Timeline:
    s = CommandStack(Timeline(fps=(30000, 1001)))
    s.execute(Command("add_track", {"id": "V1", "kind": "video"}))
    s.execute(Command("add_track", {"id": "A1", "kind": "audio"}))
    s.execute(Command("insert_clip", {"id": "a", "track_id": "V1", "media_id": "m1", "start": 10,
                                      "source_in": 5, "duration": 40}))  # fmt: skip
    s.execute(Command("insert_clip", {"id": "b", "track_id": "V1", "media_id": "m2", "start": 50,
                                      "source_in": 0, "duration": 20}))  # fmt: skip
    s.execute(Command("insert_clip", {"id": "c", "track_id": "A1", "media_id": "m1", "start": 0,
                                      "source_in": 0, "duration": 70}))  # fmt: skip
    s.execute(Command("add_marker", {"id": "mk", "frame": 33, "label": "idea"}))
    return s.timeline


def test_roundtrip_preserves_everything() -> None:
    timeline = _timeline()
    assert otio_to_timeline(timeline_to_otio(timeline)) == timeline


def test_empty_timeline_roundtrip() -> None:
    assert otio_to_timeline(timeline_to_otio(Timeline())) == Timeline()


@pytest.mark.parametrize("text", ["", "{}", "no es json", '{"OTIO_SCHEMA": "Clip.2"}'])
def test_garbage_is_a_project_error(text: str) -> None:
    with pytest.raises(ProjectError):
        otio_to_timeline(text)
