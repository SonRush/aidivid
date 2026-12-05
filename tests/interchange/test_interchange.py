"""F-26: EDL y FCPXML con ida y vuelta sin pérdida de cortes ni pistas; OTIO ya cubierto."""

from __future__ import annotations

import pytest

from aidivid.core.commands import Command, CommandStack
from aidivid.core.project import MediaRef
from aidivid.core.timeline import Timeline
from aidivid.interchange.edl import (
    EdlError,
    from_tc,
    parse_edl,
    reel_name,
    timeline_to_edl,
    to_tc,
)
from aidivid.interchange.fcpxml import parse_fcpxml, timeline_to_fcpxml
from aidivid.interchange.imports import ImportedClip, InterchangeError, build_commands

HASH = "sha256:" + "00" * 32
NAMES = {"m1": "Entrevista Cámara 1.mp4", "m2": "Música de fondo.wav"}
MEDIA = {
    "m1": MediaRef("m1", "/media/cam1.mp4", "video", HASH, 60.0, 1920, 1080, "h264", "aac"),
    "m2": MediaRef("m2", "/media/musica.wav", "audio", HASH, 120.0, None, None, None, "pcm_s16le"),
}
# El mismo nombre que viaja en los archivos sirve para enlazar al reimportar.
RESOLVE = {NAMES["m1"]: "m1", NAMES["m2"]: "m2", "Entrevista Cámara 1.mp4": "m1"}


def _timeline(fps: tuple[int, int] = (25, 1)) -> Timeline:
    s = CommandStack(Timeline(fps=fps))
    for track_id, kind in (("V1", "video"), ("V2", "video"), ("A1", "audio")):
        s.execute(Command("add_track", {"id": track_id, "kind": kind}))
    specs = [
        ("c1", "V1", "m1", 0, 10, 50),
        ("c2", "V1", "m1", 60, 100, 40),
        ("c3", "V2", "m1", 20, 0, 25),
        ("c4", "A1", "m2", 0, 500, 125),
    ]
    for cid, track, media, start, source_in, duration in specs:
        s.execute(Command("insert_clip", {"id": cid, "track_id": track, "media_id": media,
                                          "start": start, "source_in": source_in,
                                          "duration": duration}))  # fmt: skip
    return s.timeline


def _shape(timeline: Timeline) -> list[tuple[str, str, list[tuple[str, int, int, int]]]]:
    return [
        (t.id, t.kind, [(c.media_id, c.start, c.source_in, c.duration) for c in t.sorted_clips()])
        for t in timeline.tracks
    ]


def _apply(commands: list[Command], fps: tuple[int, int]) -> Timeline:
    return CommandStack(Timeline(fps=fps)).execute_transaction(commands)


def test_timecode_roundtrip_and_validation() -> None:
    for frames in (0, 24, 25, 3600 * 25 + 7):
        assert from_tc(to_tc(frames, (25, 1)), (25, 1)) == frames
    assert to_tc(30, (30000, 1001)) == "00:00:01:00"  # fps fraccionario: base entera de 30
    with pytest.raises(EdlError):
        from_tc("00:00:00:30", (25, 1))
    with pytest.raises(EdlError):
        to_tc(-1, (25, 1))
    assert reel_name("Entrevista Cámara 1.mp4") == "ENTREVIS"
    assert reel_name("???") == "AX"


@pytest.mark.parametrize("fps", [(25, 1), (30, 1), (24, 1)])
def test_edl_roundtrip_keeps_cuts_and_tracks(fps: tuple[int, int]) -> None:
    original = _timeline(fps)
    text = timeline_to_edl(original, NAMES, "Mi proyecto")
    assert text.startswith("TITLE: Mi proyecto")
    events = parse_edl(text, fps)
    assert len(events) == 4
    clips = [
        ImportedClip(e.track_id, e.kind, e.clip_name, e.start, e.source_in, e.duration)
        for e in events
    ]
    rebuilt = _apply(build_commands(Timeline(fps=fps), clips, RESOLVE), fps)
    assert sorted(_shape(rebuilt)) == sorted(_shape(original))


def test_edl_rejects_unsupported_content() -> None:
    header = "TITLE: X\nFCM: NON-DROP FRAME\n\n"
    dissolve = (
        header + "001  AX       V     D    030 00:00:00:00 00:00:01:00 00:00:00:00 00:00:01:00\n"
    )
    with pytest.raises(EdlError, match="no soportado"):
        parse_edl(dissolve, (25, 1))
    retime = (
        header + "001  AX       V     C        00:00:00:00 00:00:02:00 00:00:00:00 00:00:01:00\n"
    )
    with pytest.raises(EdlError, match="inconsistente"):
        parse_edl(retime, (25, 1))
    with pytest.raises(EdlError, match="no contiene"):
        parse_edl("TITLE: vacía\n", (25, 1))
    audio_pair = (
        header + "001  AX       AA    C        00:00:00:00 00:00:01:00 00:00:00:00 00:00:01:00\n"
    )
    with pytest.raises(EdlError, match="tipo de pista"):
        parse_edl(audio_pair, (25, 1))


@pytest.mark.parametrize("fps", [(25, 1), (30000, 1001)])
def test_fcpxml_roundtrip_keeps_cuts_and_tracks(fps: tuple[int, int]) -> None:
    original = _timeline(fps)
    xml = timeline_to_fcpxml(original, MEDIA, NAMES, "Demo")
    assert xml.startswith('<?xml version="1.0"')
    parsed = parse_fcpxml(xml, fps)
    rebuilt = _apply(build_commands(Timeline(fps=fps), parsed, RESOLVE), fps)
    assert sorted(_shape(rebuilt)) == sorted(_shape(original))


def test_fcpxml_rejects_malicious_or_broken_input() -> None:
    bomb = '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;&a;&a;">]><fcpxml>&b;</fcpxml>'
    for bad in (bomb, "<fcpxml>", "<otro/>", "<fcpxml version='1.10'/>", "x" * (21 * 1024 * 1024)):
        with pytest.raises(InterchangeError):
            parse_fcpxml(bad, (25, 1))
    inexact = (
        '<fcpxml><resources><asset id="r2" name="a"/></resources><asset-clip ref="r2" lane="1" '
        'offset="1/3s" start="0s" duration="1/25s"/></fcpxml>'
    )
    with pytest.raises(InterchangeError, match="fotograma exacto"):
        parse_fcpxml(inexact, (25, 1))


def test_build_commands_errors() -> None:
    empty = Timeline(fps=(25, 1))
    with pytest.raises(InterchangeError, match="no hay clips"):
        build_commands(empty, [], RESOLVE)
    unknown = [ImportedClip("V1", "video", "desconocido.mp4", 0, 0, 10)]
    with pytest.raises(InterchangeError, match="no está en el proyecto"):
        build_commands(empty, unknown, RESOLVE)
    existing = _timeline()
    wrong_kind = [ImportedClip("A1", "video", NAMES["m1"], 0, 0, 10)]
    with pytest.raises(InterchangeError, match="otro tipo"):
        build_commands(existing, wrong_kind, RESOLVE)
    taken = [ImportedClip("c1", "video", NAMES["m1"], 0, 0, 10)]
    with pytest.raises(InterchangeError, match="en uso"):
        build_commands(existing, taken, RESOLVE)
