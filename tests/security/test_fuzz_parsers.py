"""Fuzzing con Hypothesis: ningún analizador de entrada externa puede fallar con una excepción
que no sea del dominio (todo lo malformado debe terminar en un error controlado)."""

from __future__ import annotations

import contextlib
import json

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from aidivid.ai.copilot import CopilotError, parse_tool_calls
from aidivid.ai.silence import parse_silencedetect
from aidivid.color.cube import LutError, validate_cube
from aidivid.core.captions import CaptionError, parse_captions
from aidivid.core.commands import Command, command_from_dict
from aidivid.core.effects import EffectError, parse_effect
from aidivid.core.errors import AIDividError
from aidivid.core.timeline import Timeline
from aidivid.interchange.edl import EdlError, parse_edl
from aidivid.interchange.fcpxml import parse_fcpxml
from aidivid.interchange.imports import InterchangeError
from aidivid.interchange.otio import otio_to_timeline
from aidivid.media.qc import parse_blackdetect, parse_max_volume

FUZZ = settings(max_examples=300, deadline=None, suppress_health_check=[HealthCheck.too_slow])
TEXT = st.text(max_size=2000)
JSON_VALUE = st.recursive(
    st.none() | st.booleans() | st.integers() | st.floats(allow_nan=True) | st.text(max_size=30),
    lambda children: (
        st.lists(children, max_size=4) | st.dictionaries(st.text(max_size=12), children, max_size=4)
    ),
    max_leaves=25,
)


@FUZZ
@given(TEXT)
def test_caption_parser(text: str) -> None:
    with contextlib.suppress(CaptionError):
        parse_captions(text, (25, 1))


@FUZZ
@given(TEXT)
def test_edl_parser(text: str) -> None:
    with contextlib.suppress(EdlError):
        parse_edl(text, (25, 1))


@FUZZ
@given(TEXT)
def test_fcpxml_parser(text: str) -> None:
    with contextlib.suppress(InterchangeError):
        parse_fcpxml(text, (25, 1))


@FUZZ
@given(st.binary(max_size=3000))
def test_cube_validator(data: bytes) -> None:
    with contextlib.suppress(LutError):
        validate_cube(data)


@FUZZ
@given(TEXT)
def test_tool_call_parser_with_text(text: str) -> None:
    with contextlib.suppress(CopilotError):
        parse_tool_calls(text)


@FUZZ
@given(JSON_VALUE)
def test_tool_call_parser_with_json(value: object) -> None:
    with contextlib.suppress(CopilotError):
        parse_tool_calls(json.dumps(value))


@FUZZ
@given(TEXT)
def test_log_parsers_never_raise(text: str) -> None:
    parse_silencedetect(text, 10.0)
    parse_blackdetect(text)
    parse_max_volume(text)


@FUZZ
@given(JSON_VALUE)
def test_effect_parser(value: object) -> None:
    with contextlib.suppress(EffectError):
        parse_effect(value if isinstance(value, dict) else {"type": value})


@FUZZ
@given(st.dictionaries(st.text(max_size=12), JSON_VALUE, max_size=5))
def test_arbitrary_commands_only_fail_with_domain_errors(data: dict[str, object]) -> None:
    timeline = Timeline(fps=(25, 1))
    with contextlib.suppress(AIDividError):
        Command.apply(command_from_dict(data), timeline)


OPS = ["add_track", "insert_clip", "split_clip", "move_clip", "trim_clip", "slip_clip",
       "roll_edit", "delete_clip", "duplicate_clip", "add_marker", "set_clip_effects",
       "set_clip_gain", "set_track_audio", "add_caption", "remove_caption",
       "import_captions"]  # fmt: skip


@FUZZ
@given(st.sampled_from(OPS), st.dictionaries(st.sampled_from(
    ["id", "kind", "track_id", "media_id", "clip_id", "start", "source_in", "duration", "at",
     "new_id", "edge", "delta", "frame", "label", "effects", "gain_db", "volume_db", "muted",
     "duck_under", "text", "style", "caption_id", "prefix", "ripple", "a", "b"]), JSON_VALUE, max_size=8))  # fmt: skip
def test_known_ops_with_hostile_arguments(op: str, args: dict[str, object]) -> None:
    from aidivid.core.commands import CommandStack  # noqa: PLC0415

    stack = CommandStack(Timeline(fps=(25, 1)))
    stack.execute(Command("add_track", {"id": "V1", "kind": "video"}))
    stack.execute(Command("add_track", {"id": "A1", "kind": "audio"}))
    stack.execute(Command("insert_clip", {"id": "c1", "track_id": "V1", "media_id": "m", "start": 0,
                                          "source_in": 0, "duration": 50}))  # fmt: skip
    before = stack.timeline
    try:
        stack.execute(Command(op, args))
    except AIDividError:
        assert stack.timeline == before  # un comando rechazado no cambia nada


@FUZZ
@given(TEXT)
def test_otio_reader_only_raises_domain_errors(text: str) -> None:
    with contextlib.suppress(AIDividError):
        otio_to_timeline(text)
