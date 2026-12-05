"""F-06: plan determinista (golden) y exportación real verificada con ffprobe."""

from __future__ import annotations

import json
import subprocess
import threading
from dataclasses import replace
from pathlib import Path

import pytest
from tests.conftest import requires_ffmpeg

from aidivid.core.commands import Command, CommandStack
from aidivid.core.project import MediaRef, Settings
from aidivid.core.timeline import Timeline
from aidivid.media.probe import probe_media
from aidivid.render import export as export_mod
from aidivid.render.errors import RenderError
from aidivid.render.export import ExportCancelledError, export
from aidivid.render.plan import build_plan
from aidivid.render.profiles import PROFILES, candidate_encoders

GOLDEN = Path(__file__).resolve().parents[1] / "golden" / "plan_basic.txt"
SETTINGS = Settings(frame_rate=(25, 1), resolution=(320, 240), audio_sample_rate=48000)
HASH = "sha256:" + "00" * 32


def _ref(media_id: str, path: str, kind: str = "video", audio: str | None = "aac") -> MediaRef:
    return MediaRef(id=media_id, path=path, kind=kind, fingerprint=HASH, audio_codec=audio)  # type: ignore[arg-type]


def _timeline(clips: list[tuple[str, str, int, int, int]]) -> Timeline:
    s = CommandStack(Timeline(fps=(25, 1)))
    s.execute(Command("add_track", {"id": "V1", "kind": "video"}))
    s.execute(Command("add_track", {"id": "A1", "kind": "audio"}))
    for cid, track, start, source_in, duration in clips:
        s.execute(
            Command("insert_clip", {"id": cid, "track_id": track, "media_id": "m", "start": start,
                                    "source_in": source_in, "duration": duration})
        )  # fmt: skip
    return s.timeline


def test_plan_is_deterministic_and_matches_golden() -> None:
    timeline = _timeline([("a", "V1", 0, 10, 25), ("b", "V1", 25, 0, 25), ("c", "A1", 0, 0, 50)])
    media = {"m": _ref("m", "/media/clip.mp4")}
    first = build_plan(timeline, SETTINGS, media)
    assert first == build_plan(timeline, SETTINGS, media)
    assert first.duration_frames == 50
    assert first.duration_s == 2.0
    if not GOLDEN.exists():  # primera generación: revisar a mano y versionar
        GOLDEN.write_text(first.filtergraph + "\n", encoding="utf-8", newline="\n")
    assert first.filtergraph + "\n" == GOLDEN.read_text(encoding="utf-8")


def test_plan_rejects_too_many_clips() -> None:
    many = _timeline([(f"c{n}", "V1", n * 5, 0, 5) for n in range(101)])
    with pytest.raises(RenderError, match="divide la edición"):
        build_plan(many, SETTINGS, {"m": _ref("m", "/x/a.mp4")})


def test_plan_errors() -> None:
    with pytest.raises(RenderError, match="vacía"):
        build_plan(Timeline(fps=(25, 1)), SETTINGS, {})
    with pytest.raises(RenderError, match="falta el medio"):
        build_plan(_timeline([("a", "V1", 0, 0, 10)]), SETTINGS, {})


def test_audio_only_media_has_no_video_chain() -> None:
    timeline = _timeline([("a", "A1", 0, 0, 25)])
    plan = build_plan(timeline, SETTINGS, {"m": _ref("m", "/x/t.wav", "audio", "pcm_s16le")})
    assert "overlay" not in plan.filtergraph
    assert "atrim" in plan.filtergraph


def test_profiles_pick_available_encoders_in_order() -> None:
    profile = PROFILES["mp4-h264"]
    got = candidate_encoders(profile, frozenset({"h264_nvenc", "libx264", "otro"}))
    assert [name for name, _ in got] == ["libx264", "h264_nvenc"]
    assert candidate_encoders(profile, frozenset()) == []


def _probe(path: Path) -> dict[str, object]:
    done = subprocess.run(
        ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
        capture_output=True, text=True, check=True,
    )  # fmt: skip
    return json.loads(done.stdout)  # type: ignore[no-any-return]


@requires_ffmpeg
def test_export_cut_and_reorder_verified_with_ffprobe(sample_video: Path, tmp_path: Path) -> None:
    ref = probe_media(str(sample_video))
    media = {"m": replace(ref, id="m")}
    # Dos mitades del vídeo de 2 s intercambiadas: la duración total sigue siendo 2,0 s.
    timeline = _timeline([("b", "V1", 0, 25, 25), ("a", "V1", 25, 0, 25)])
    plan = build_plan(timeline, SETTINGS, media)
    seen: list[float] = []
    out = tmp_path / "salida.mp4"
    result = export(plan, PROFILES["mp4-h264"], out, on_progress=seen.append)
    assert out.is_file()
    assert not (tmp_path / "salida.mp4.part").exists()
    assert result.video_codec in ("h264",)
    assert result.audio_codec == "aac"
    assert abs(result.duration_s - 2.0) < 0.1
    assert seen[-1] == 1.0
    assert seen == sorted(seen)
    info = _probe(out)
    streams = {s["codec_type"]: s for s in info["streams"]}  # type: ignore[attr-defined]
    frame = 1 / 25
    v_dur = float(streams["video"]["duration"])
    a_dur = float(streams["audio"]["duration"])
    assert abs(v_dur - a_dur) <= frame * 2  # sincronía A/V dentro de ±1-2 fotogramas
    assert (streams["video"]["width"], streams["video"]["height"]) == (320, 240)
    assert streams["video"]["r_frame_rate"] == "25/1"


@requires_ffmpeg
def test_export_falls_back_to_next_encoder(
    sample_video: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ref = probe_media(str(sample_video))
    plan = build_plan(_timeline([("a", "V1", 0, 0, 25)]), SETTINGS, {"m": replace(ref, id="m")})
    bogus = replace(
        PROFILES["mp4-h264"], video=(("codificador_falso", ()), PROFILES["mp4-h264"].video[0])
    )
    monkeypatch.setattr(
        export_mod,
        "available_encoders",
        lambda _e=None: frozenset({"codificador_falso", "libx264"}),
    )
    result = export(plan, bogus, tmp_path / "fallback.mp4")
    assert result.encoder == "libx264"


@requires_ffmpeg
def test_export_reports_failure_when_no_encoder_works(
    sample_video: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ref = probe_media(str(sample_video))
    plan = build_plan(_timeline([("a", "V1", 0, 0, 25)]), SETTINGS, {"m": replace(ref, id="m")})
    monkeypatch.setattr(export_mod, "available_encoders", lambda _e=None: frozenset())
    with pytest.raises(RenderError, match="ningún codificador"):
        export(plan, PROFILES["mp4-h264"], tmp_path / "x.mp4")
    assert not list(tmp_path.glob("x.mp4*"))


@requires_ffmpeg
def test_export_can_be_cancelled_and_cleans_up(sample_video: Path, tmp_path: Path) -> None:
    ref = probe_media(str(sample_video))
    # 80 clips a 1080p para dar tiempo a cancelar.
    clips = [(f"c{n}", "V1", n * 25, 0, 25) for n in range(80)]
    timeline = _timeline(clips)
    plan = build_plan(
        timeline, replace(SETTINGS, resolution=(1920, 1080)), {"m": replace(ref, id="m")}
    )
    cancel = threading.Event()
    started = threading.Event()

    def progress(p: float) -> None:
        if p > 0:
            started.set()
            cancel.set()

    threading.Timer(3.0, cancel.set).start()  # por si el progreso tarda en llegar
    out = tmp_path / "cancelado.mp4"
    with pytest.raises(ExportCancelledError):
        export(plan, PROFILES["mp4-h264"], out, on_progress=progress, cancel=cancel)
    assert not out.exists()
    assert not (tmp_path / "cancelado.mp4.part").exists()


def test_build_args_script_option_by_ffmpeg_version(tmp_path: Path) -> None:
    from aidivid.render.export import build_args  # noqa: PLC0415

    plan = build_plan(_timeline([("a", "V1", 0, 0, 25)]), SETTINGS, {"m": _ref("m", "/x/a.mp4")})
    profile = PROFILES["mp4-h264"]
    new = build_args(plan, profile, profile.video[0], tmp_path / "g", tmp_path / "o", "ffmpeg")
    old = build_args(
        plan, profile, profile.video[0], tmp_path / "g", tmp_path / "o", "ffmpeg",
        modern_script_option=False,
    )  # fmt: skip
    assert "-/filter_complex" in new
    assert "-filter_complex_script" in old
    assert new.count("-protocol_whitelist") == 1
