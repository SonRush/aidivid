"""F-03 y propiedad central: aplicar comandos y deshacerlos devuelve al estado inicial."""

from __future__ import annotations

import time
from itertools import pairwise
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from aidivid.core.commands import Command, CommandStack, command_from_dict
from aidivid.core.timeline import EditError, Timeline, snap, snap_points, timeline_to_dict


def _stack() -> CommandStack:
    stack = CommandStack(Timeline(fps=(25, 1)))
    stack.execute(Command("add_track", {"id": "V1", "kind": "video"}))
    stack.execute(Command("add_track", {"id": "A1", "kind": "audio"}))
    stack.execute(
        Command("insert_clip", {"id": "c1", "track_id": "V1", "media_id": "m", "start": 0,
                                "source_in": 10, "duration": 100})
    )  # fmt: skip
    return stack


def _clips(stack: CommandStack, track: str = "V1") -> list[tuple[str, int, int, int]]:
    return [
        (c.id, c.start, c.source_in, c.duration) for c in stack.timeline.track(track).sorted_clips()
    ]


def test_split_keeps_source_continuity() -> None:
    s = _stack()
    s.execute(Command("split_clip", {"clip_id": "c1", "at": 40, "new_id": "c2"}))
    assert _clips(s) == [("c1", 0, 10, 40), ("c2", 40, 50, 60)]
    assert s.timeline.duration == 100


@pytest.mark.parametrize("at", [0, 100, -5, 500])
def test_split_outside_clip_rejected(at: int) -> None:
    s = _stack()
    with pytest.raises(EditError):
        s.execute(Command("split_clip", {"clip_id": "c1", "at": at, "new_id": "c2"}))
    assert len(_clips(s)) == 1  # estado intacto


def test_trim_move_slip_roll() -> None:
    s = _stack()
    s.execute(Command("split_clip", {"clip_id": "c1", "at": 40, "new_id": "c2"}))
    s.execute(Command("roll_edit", {"clip_id": "c1", "delta": 10}))
    assert _clips(s) == [("c1", 0, 10, 50), ("c2", 50, 60, 50)]
    s.execute(Command("trim_clip", {"clip_id": "c2", "edge": "start", "delta": 5}))
    assert _clips(s)[1] == ("c2", 55, 65, 45)
    s.execute(Command("slip_clip", {"clip_id": "c2", "delta": -5}))
    assert _clips(s)[1] == ("c2", 55, 60, 45)
    s.execute(Command("move_clip", {"clip_id": "c2", "start": 200}))
    assert _clips(s)[1][1] == 200


def test_overlaps_and_invalid_rejected() -> None:
    s = _stack()
    bad: list[Command] = [
        Command("insert_clip", {"id": "x", "track_id": "V1", "media_id": "m", "start": 50,
                                "source_in": 0, "duration": 10}),
        Command("insert_clip", {"id": "c1", "track_id": "V1", "media_id": "m", "start": 500,
                                "source_in": 0, "duration": 10}),  # id repetido
        Command("insert_clip", {"id": "y", "track_id": "V1", "media_id": "m", "start": 500,
                                "source_in": 0, "duration": 0}),
        Command("move_clip", {"clip_id": "c1", "track_id": "A1", "start": 0}),  # otro tipo
        Command("trim_clip", {"clip_id": "c1", "edge": "end", "delta": -100}),
        Command("nope", {}),
    ]  # fmt: skip
    for command in bad:
        with pytest.raises(EditError):
            s.execute(command)
    assert _clips(s) == [("c1", 0, 10, 100)]


def test_ripple_delete_closes_gap() -> None:
    s = _stack()
    s.execute(Command("split_clip", {"clip_id": "c1", "at": 40, "new_id": "c2"}))
    s.execute(Command("delete_clip", {"clip_id": "c1", "ripple": True}))
    assert _clips(s) == [("c2", 0, 50, 60)]
    s.execute(Command("duplicate_clip", {"clip_id": "c2", "new_id": "c3"}))
    s.execute(Command("delete_clip", {"clip_id": "c2"}))  # sin ripple deja hueco
    assert _clips(s) == [("c3", 60, 50, 60)]


def test_undo_redo_and_transaction() -> None:
    s = _stack()
    before = s.timeline
    s.execute_transaction(
        [
            Command("split_clip", {"clip_id": "c1", "at": 30, "new_id": "c2"}),
            Command("split_clip", {"clip_id": "c2", "at": 60, "new_id": "c3"}),
        ]
    )
    assert len(_clips(s)) == 3
    s.undo()  # un solo paso deshace toda la transacción
    assert s.timeline.track("V1").clips == before.track("V1").clips
    s.redo()
    assert len(_clips(s)) == 3
    with pytest.raises(EditError):  # transacción con un fallo: todo o nada
        s.execute_transaction(
            [Command("delete_clip", {"clip_id": "c3"}), Command("delete_clip", {"clip_id": "zz"})]
        )
    assert len(_clips(s)) == 3
    with pytest.raises(EditError):
        CommandStack().undo()
    with pytest.raises(EditError):
        CommandStack().redo()


def test_snapping() -> None:
    s = _stack()
    s.execute(Command("add_marker", {"id": "mk", "frame": 250, "label": "x"}))
    pts = snap_points(s.timeline)
    assert pts == [0, 100, 250]
    assert snap(97, pts, 5) == 100
    assert snap(180, pts, 5) == 180
    assert snap_points(s.timeline, exclude_clip="c1") == [0, 250]


def test_command_from_dict_validation() -> None:
    assert (
        command_from_dict({"op": "add_track", "args": {"id": "t", "kind": "video"}}).op
        == "add_track"
    )
    for bad in (
        {},
        {"op": 3},
        {"op": "x"},
        {"op": "add_track", "args": []},
        {"op": "add_track", "z": 1},
    ):
        with pytest.raises(EditError):
            command_from_dict(bad)


_ids = st.integers(0, 6).map(lambda n: f"c{n}")
_commands = st.one_of(
    st.builds(lambda i, s_, si, d: Command("insert_clip", {"id": f"n{i}", "track_id": "V1", "media_id": "m",
              "start": s_, "source_in": si, "duration": d}),
              st.integers(0, 50), st.integers(0, 300), st.integers(0, 50), st.integers(1, 60)),
    st.builds(lambda c, a, n: Command("split_clip", {"clip_id": c, "at": a, "new_id": f"s{n}"}),
              _ids, st.integers(0, 400), st.integers(0, 50)),
    st.builds(lambda c, st_: Command("move_clip", {"clip_id": c, "start": st_}), _ids, st.integers(0, 400)),
    st.builds(lambda c, e, d: Command("trim_clip", {"clip_id": c, "edge": e, "delta": d}),
              _ids, st.sampled_from(["start", "end"]), st.integers(-30, 30)),
    st.builds(lambda c, r: Command("delete_clip", {"clip_id": c, "ripple": r}), _ids, st.booleans()),
    st.builds(lambda c, n: Command("duplicate_clip", {"clip_id": c, "new_id": f"d{n}"}), _ids, st.integers(0, 50)),
    st.builds(lambda c, d: Command("slip_clip", {"clip_id": c, "delta": d}), _ids, st.integers(-20, 20)),
)  # fmt: skip


def _seeded() -> CommandStack:
    s = CommandStack(Timeline(fps=(25, 1)))
    s.execute(Command("add_track", {"id": "V1", "kind": "video"}))
    for n in range(7):
        s.execute(Command("insert_clip", {"id": f"c{n}", "track_id": "V1", "media_id": "m",
                                          "start": n * 100, "source_in": 0, "duration": 80}))  # fmt: skip
    return s


@settings(max_examples=150, deadline=None)
@given(st.lists(_commands, max_size=25))
def test_property_undo_all_restores_initial_state(commands: list[Command]) -> None:
    s = _seeded()
    initial = s.timeline
    applied = 0
    for command in commands:
        try:
            s.execute(command)
            applied += 1
        except EditError:
            pass  # una orden inválida no debe alterar el estado (se comprueba abajo)
        else:
            for track in s.timeline.tracks:  # invariante: sin solapes ni duraciones inválidas
                ordered = track.sorted_clips()
                assert all(c.duration >= 1 and c.start >= 0 for c in ordered)
                assert all(a.end <= b.start for a, b in pairwise(ordered))
    final = s.timeline
    for _ in range(applied):
        s.undo()
    assert s.timeline == initial
    for _ in range(applied):
        s.redo()
    assert s.timeline == final


def test_failed_command_never_mutates() -> None:
    s = _seeded()
    snapshot = s.timeline
    with pytest.raises(EditError):
        s.execute(Command("trim_clip", {"clip_id": "c3", "edge": "end", "delta": 500}))
    assert s.timeline is snapshot


def test_dict_shape() -> None:
    data: dict[str, Any] = timeline_to_dict(_stack().timeline)
    assert data["duration"] == 100
    assert data["fps"] == {"num": 25, "den": 1}


def test_performance_500_clips_under_budget() -> None:
    """NF-06/NF-07 (aprox.): construir y editar 500 clips es instantáneo en el dominio puro."""
    s = CommandStack(Timeline(fps=(30, 1)))
    s.execute(Command("add_track", {"id": "V1", "kind": "video"}))
    t0 = time.perf_counter()
    for n in range(500):
        s.execute(Command("insert_clip", {"id": f"c{n}", "track_id": "V1", "media_id": "m",
                                          "start": n * 60, "source_in": 0, "duration": 50}))  # fmt: skip
    build = time.perf_counter() - t0
    t1 = time.perf_counter()
    s.execute(Command("split_clip", {"clip_id": "c250", "at": 250 * 60 + 10, "new_id": "z"}))
    one_edit = time.perf_counter() - t1
    assert one_edit < 0.1, one_edit  # NF-07: < 100 ms
    assert build < 5.0, build
