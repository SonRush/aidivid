"""F-07, F-09, F-11, F-12: fotogramas clave, efectos, subtítulos, comandos y persistencia."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from aidivid.color.cube import LutError, validate_cube
from aidivid.core.captions import CaptionError, parse_captions
from aidivid.core.commands import Command, CommandStack
from aidivid.core.effects import EffectError, effect_to_dict, parse_effect
from aidivid.core.keyframes import Keyframe, KeyframeError, ease, evaluate
from aidivid.core.timeline import EditError, Timeline
from aidivid.interchange.otio import otio_to_timeline, timeline_to_otio
from aidivid.render.ass import build_ass
from aidivid.render.expr import expression

EASE = (0.42, 0.0, 0.58, 1.0)


def test_linear_interpolation_and_clamping() -> None:
    kf = [Keyframe(0, 0.0), Keyframe(10, 1.0)]
    assert evaluate(kf, -5) == 0.0
    assert evaluate(kf, 5) == pytest.approx(0.5)
    assert evaluate(kf, 99) == 1.0


def test_bezier_is_monotonic_and_hits_the_ends() -> None:
    assert ease(0.0, EASE) == 0.0
    assert ease(1.0, EASE) == pytest.approx(1.0, abs=1e-6)
    assert ease(0.5, EASE) == pytest.approx(0.5, abs=1e-3)
    assert ease(0.25, EASE) < 0.25  # ease-in-out arranca lento
    values = [ease(n / 50, EASE) for n in range(51)]
    assert values == sorted(values)


@given(st.floats(0, 1), st.floats(0, 1), st.floats(0, 1), st.floats(0, 1))
def test_bezier_stays_bounded_for_any_curve(x1: float, y1: float, x2: float, y2: float) -> None:
    for progress in (0.0, 0.3, 0.7, 1.0):
        assert -1.0 <= ease(progress, (x1, y1, x2, y2)) <= 2.0


def test_keyframe_validation() -> None:
    with pytest.raises(KeyframeError):
        evaluate([], 0)
    with pytest.raises(KeyframeError):
        evaluate([Keyframe(5, 0), Keyframe(5, 1)], 0)
    with pytest.raises(KeyframeError):
        evaluate([Keyframe(0, 0, (2.0, 0, 0.5, 1)), Keyframe(5, 1)], 1)


def test_effect_defaults_ranges_and_roundtrip() -> None:
    effect = parse_effect({"type": "saturation"})
    assert effect.params["amount"] == 1.0
    animated = parse_effect(
        {
            "type": "brightness_contrast",
            "params": {
                "brightness": {"keyframes": [{"frame": 0, "value": 0}, {"frame": 10, "value": 0.5}]}
            },
        }
    )
    assert parse_effect(effect_to_dict(animated)) == animated


@pytest.mark.parametrize(
    "bad",
    [
        {"type": "nope"},
        {"type": "saturation", "params": {"amount": 99}},
        {"type": "saturation", "params": {"amount": True}},
        {"type": "saturation", "params": {"x": 1}},
        {"type": "blur", "params": {"sigma": {"keyframes": [{"frame": 0, "value": 1}]}}},
        {"type": "fade_in", "params": {"frames": 1.5}},
        {"type": "lut", "params": {"file": "../x.cube"}},
        {"type": "lut"},
        {"type": "saturation", "extra": 1},
    ],
)
def test_effect_rejects_invalid(bad: dict[str, object]) -> None:
    with pytest.raises(EffectError):
        parse_effect(bad)


def test_expression_for_animated_values() -> None:
    effect = parse_effect(
        {
            "type": "saturation",
            "params": {
                "amount": {
                    "keyframes": [
                        {"frame": 0, "value": 1, "easing": list(EASE)},
                        {"frame": 25, "value": 2},
                    ]
                }
            },
        }
    )
    expr = expression(effect.params["amount"], (25, 1))
    assert expr.startswith("if(")
    assert "lt(t," in expr
    assert expression(1.5, (25, 1)) == "1.500000"


SRT = "1\n00:00:00,000 --> 00:00:01,000\nHola\n\n2\n00:00:01,500 --> 00:00:02,000\nMundo\ndos líneas\n"
VTT = "WEBVTT\n\n00:01.000 --> 00:02.000\nHi\n"


def test_parse_srt_and_vtt() -> None:
    srt = parse_captions(SRT, (25, 1))
    assert [(c.start, c.duration, c.text) for c in srt] == [
        (0, 25, "Hola"),
        (38, 12, "Mundo\ndos líneas"),
    ]
    vtt = parse_captions(VTT, (25, 1))
    assert (vtt[0].start, vtt[0].duration) == (25, 25)


@pytest.mark.parametrize("bad", ["", "texto sin tiempos", "1\n00:00:02,000 --> 00:00:01,000\nx\n"])
def test_parse_captions_rejects_garbage(bad: str) -> None:
    with pytest.raises(CaptionError):
        parse_captions(bad, (25, 1))


def _stack() -> CommandStack:
    s = CommandStack(Timeline(fps=(25, 1)))
    s.execute(Command("add_track", {"id": "V1", "kind": "video"}))
    s.execute(Command("add_track", {"id": "A1", "kind": "audio"}))
    s.execute(Command("add_track", {"id": "A2", "kind": "audio"}))
    s.execute(
        Command(
            "insert_clip",
            {
                "id": "c1",
                "track_id": "V1",
                "media_id": "m",
                "start": 0,
                "source_in": 0,
                "duration": 100,
            },
        )
    )
    return s


def test_commands_set_effects_gain_and_track_audio_with_undo() -> None:
    s = _stack()
    effects = [
        {"type": "fade_in", "params": {"frames": 10}},
        {"type": "fade_out", "params": {"frames": 10}},
    ]
    s.execute(Command("set_clip_effects", {"clip_id": "c1", "effects": effects}))
    s.execute(Command("set_clip_gain", {"clip_id": "c1", "gain_db": -6}))
    s.execute(Command("set_track_audio", {"track_id": "A1", "volume_db": -3, "muted": True}))
    s.execute(Command("set_track_audio", {"track_id": "A1", "duck_under": "A2"}))
    clip = s.timeline.find_clip("c1")[1]
    assert clip.gain_db == -6
    assert len(clip.effects) == 2
    assert s.timeline.track("A1").duck_under == "A2"
    # Dividir quita el fundido de salida de la primera mitad y el de entrada de la segunda.
    s.execute(Command("split_clip", {"clip_id": "c1", "at": 50, "new_id": "c2"}))
    left, right = s.timeline.find_clip("c1")[1], s.timeline.find_clip("c2")[1]
    assert [e.type for e in left.effects] == ["fade_in"]
    assert [e.type for e in right.effects] == ["fade_out"]
    while s.can_undo:
        s.undo()
    assert s.timeline.tracks == ()


@pytest.mark.parametrize(
    ("op", "args"),
    [
        ("set_clip_effects", {"clip_id": "c1", "effects": "x"}),
        ("set_clip_effects", {"clip_id": "nope", "effects": []}),
        ("set_clip_gain", {"clip_id": "c1", "gain_db": 999}),
        ("set_track_audio", {"track_id": "A1", "duck_under": "A1"}),
        ("set_track_audio", {"track_id": "A1", "duck_under": "V1"}),
        ("set_track_audio", {"track_id": "A1", "muted": "si"}),
        ("set_track_audio", {"track_id": "A1", "otro": 1}),
        ("add_caption", {"text": " ", "start": 0, "duration": 5}),
        ("add_caption", {"text": "x", "start": 0, "duration": 5, "style": "raro"}),
        ("add_caption", {"text": "x", "start": -1, "duration": 5}),
        ("remove_caption", {"caption_id": "nada"}),
        ("import_captions", {"text": "basura", "prefix": "s"}),
    ],
)
def test_invalid_new_commands_leave_state_unchanged(op: str, args: dict[str, object]) -> None:
    s = _stack()
    before = s.timeline
    with pytest.raises(EditError):
        s.execute(Command(op, args))
    assert s.timeline == before


def test_duck_cycle_is_rejected() -> None:
    s = _stack()
    s.execute(Command("set_track_audio", {"track_id": "A1", "duck_under": "A2"}))
    with pytest.raises(EditError):
        s.execute(Command("set_track_audio", {"track_id": "A2", "duck_under": "A1"}))


def test_captions_commands_and_otio_roundtrip() -> None:
    s = _stack()
    s.execute(Command("add_caption", {"id": "t1", "text": "Título", "start": 0, "duration": 25,
                                      "style": "title"}))  # fmt: skip
    s.execute(Command("import_captions", {"text": SRT, "prefix": "sub"}))
    s.execute(Command("set_clip_effects", {"clip_id": "c1", "effects": [
        {"type": "saturation", "params": {"amount": {"keyframes": [
            {"frame": 0, "value": 1, "easing": list(EASE)}, {"frame": 20, "value": 0}]}}},
        {"type": "lut", "params": {"file": "look.cube"}},
    ]}))  # fmt: skip
    s.execute(Command("set_clip_gain", {"clip_id": "c1", "gain_db": -4.5}))
    s.execute(Command("set_track_audio", {"track_id": "A1", "volume_db": -2, "duck_under": "A2"}))
    assert len(s.timeline.captions) == 3
    assert otio_to_timeline(timeline_to_otio(s.timeline, "demo")) == s.timeline
    s.execute(Command("remove_caption", {"caption_id": "t1"}))
    assert len(s.timeline.captions) == 2


def test_ass_escapes_and_orders_captions() -> None:
    s = _stack()
    s.execute(Command("add_caption", {"id": "b", "text": "{\\an9}Dos\nlíneas", "start": 30,
                                      "duration": 10}))  # fmt: skip
    s.execute(Command("add_caption", {"id": "a", "text": "Uno", "start": 0, "duration": 10,
                                      "style": "lower_third"}))  # fmt: skip
    text = build_ass(s.timeline.captions, (25, 1), 1280, 720)
    assert text.index("Uno") < text.index("Dos")
    assert "{\\an9}" not in text.split("[Events]")[1]
    assert "\\N" in text
    assert "Dialogue: 0,0:00:00.00,0:00:00.40" in text


def _cube(size: int) -> bytes:
    rows = [f"{r / (size - 1)} {g / (size - 1)} {b / (size - 1)}"
            for b in range(size) for g in range(size) for r in range(size)]  # fmt: skip
    return (f'TITLE "x"\n# comentario\nLUT_3D_SIZE {size}\n' + "\n".join(rows)).encode()


def test_cube_validation() -> None:
    assert validate_cube(_cube(2)) == 2
    assert validate_cube(_cube(3)) == 3
    for bad in (
        b"",
        b"LUT_3D_SIZE 2\n0 0 0\n",
        b"LUT_1D_SIZE 4\n",
        b"LUT_3D_SIZE 1000\n",
        b"\xff\xfe",
        b"LUT_3D_SIZE 2\n" + b"a b c\n" * 8,
        b"LUT_3D_SIZE 2\n" + b"nan 0 0\n" * 8,
        b"LUT_3D_SIZE 2\n" + b"0 0\n" * 8,
        b"x" * (9 * 1024 * 1024),
    ):
        with pytest.raises(LutError):
            validate_cube(bad)


def test_clip_speed_rescales_duration_and_keeps_the_source_span() -> None:
    s = _stack()
    s.execute(Command("set_clip_speed", {"clip_id": "c1", "speed": 2.0}))
    clip = s.timeline.find_clip("c1")[1]
    assert (clip.speed, clip.duration, clip.source_span) == (2.0, 50, 100)
    s.execute(Command("set_clip_speed", {"clip_id": "c1", "speed": 0.5}))
    clip = s.timeline.find_clip("c1")[1]
    assert (clip.duration, clip.source_span) == (200, 100)  # el mismo tramo del medio
    s.undo()
    assert s.timeline.find_clip("c1")[1].speed == 2.0


def test_clip_speed_is_validated_and_blocked_by_neighbours() -> None:
    s = _stack()
    for bad in (0.1, 5, "2", True, None):
        with pytest.raises(EditError):
            s.execute(Command("set_clip_speed", {"clip_id": "c1", "speed": bad}))
    s.execute(Command("insert_clip", {"id": "c2", "track_id": "V1", "media_id": "m", "start": 100,
                                      "source_in": 0, "duration": 10}))  # fmt: skip
    with pytest.raises(EditError):  # a 0.5x ocuparía 200 fotogramas y pisaría a c2
        s.execute(Command("set_clip_speed", {"clip_id": "c1", "speed": 0.5}))


def test_split_and_trim_of_a_fast_clip_keep_the_media_in_sync() -> None:
    s = _stack()
    s.execute(Command("set_clip_speed", {"clip_id": "c1", "speed": 2.0}))  # 50 fotogramas
    s.execute(Command("split_clip", {"clip_id": "c1", "at": 20, "new_id": "c1b"}))
    right = s.timeline.find_clip("c1b")[1]
    assert (right.source_in, right.duration, right.speed) == (
        40,
        30,
        2.0,
    )  # 20 en pantalla = 40 del medio
    s.execute(Command("trim_clip", {"clip_id": "c1b", "edge": "start", "delta": 5}))
    assert s.timeline.find_clip("c1b")[1].source_in == 50


def test_speed_survives_the_otio_round_trip() -> None:
    s = _stack()
    s.execute(Command("set_clip_speed", {"clip_id": "c1", "speed": 1.5}))
    assert otio_to_timeline(timeline_to_otio(s.timeline, "demo")) == s.timeline
