"""F-09, F-11, F-12 con ffmpeg real: color, LUT, sonoridad, *ducking* y subtítulos grabados."""

from __future__ import annotations

import re
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest
from tests.conftest import requires_ffmpeg

from aidivid.core.commands import Command, CommandStack
from aidivid.core.project import Settings
from aidivid.core.timeline import Timeline
from aidivid.media.probe import probe_media
from aidivid.render.errors import RenderError
from aidivid.render.export import export
from aidivid.render.plan import RenderPlan, build_plan
from aidivid.render.profiles import PROFILES

SETTINGS = Settings(frame_rate=(25, 1), resolution=(320, 240), audio_sample_rate=48000)
W, H = 320, 240


def _stack(media_id: str) -> CommandStack:
    s = CommandStack(Timeline(fps=(25, 1)))
    s.execute(Command("add_track", {"id": "V1", "kind": "video"}))
    s.execute(Command("add_track", {"id": "A1", "kind": "audio"}))
    s.execute(Command("insert_clip", {"id": "c1", "track_id": "V1", "media_id": media_id,
                                      "start": 0, "source_in": 0, "duration": 50}))  # fmt: skip
    return s


def _plan(sample: Path, edit: list[Command], assets: Path | None = None) -> RenderPlan:
    ref = replace(probe_media(str(sample)), id="m")
    stack = _stack("m")
    for command in edit:
        stack.execute(command)
    return build_plan(stack.timeline, SETTINGS, {"m": ref}, assets_dir=assets)


def _render(plan: RenderPlan, out: Path, **kw: float) -> Path:
    export(plan, PROFILES["mp4-h264"], out, **kw)  # type: ignore[arg-type]
    return out


def _frame(path: Path, second: float) -> bytes:
    done = subprocess.run(
        ["ffmpeg", "-v", "error", "-ss", str(second), "-i", str(path), "-frames:v", "1",
         "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        capture_output=True, check=True,
    )  # fmt: skip
    assert len(done.stdout) == W * H * 3
    return done.stdout


def _mean_abs_diff(a: bytes, b: bytes) -> float:
    return sum(abs(x - y) for x, y in zip(a, b, strict=True)) / len(a)


def _effects(*effects: dict[str, object]) -> Command:
    return Command("set_clip_effects", {"clip_id": "c1", "effects": list(effects)})


@requires_ffmpeg
def test_desaturation_makes_pixels_gray(sample_video: Path, tmp_path: Path) -> None:
    plan = _plan(sample_video, [_effects({"type": "saturation", "params": {"amount": 0}})])
    frame = _frame(_render(plan, tmp_path / "gray.mp4"), 0.5)
    spread = max(
        max(frame[i : i + 3]) - min(frame[i : i + 3]) for i in range(0, len(frame), 3 * 97)
    )
    assert spread <= 6  # R≈G≈B salvo error de cuantización


def _cube(size: int, invert: bool) -> str:
    rows = []
    for b in range(size):
        for g in range(size):
            for r in range(size):
                v = [r / (size - 1), g / (size - 1), b / (size - 1)]
                rows.append(" ".join(f"{1 - x if invert else x:.6f}" for x in v))
    return f"LUT_3D_SIZE {size}\n" + "\n".join(rows) + "\n"


@requires_ffmpeg
def test_lut_identity_is_neutral_and_inverse_is_not(sample_video: Path, tmp_path: Path) -> None:
    luts = tmp_path / "luts"
    luts.mkdir()
    (luts / "id.cube").write_text(_cube(17, invert=False), encoding="utf-8")
    (luts / "inv.cube").write_text(_cube(17, invert=True), encoding="utf-8")
    base = _frame(_render(_plan(sample_video, []), tmp_path / "base.mp4"), 0.5)

    def with_lut(name: str) -> bytes:
        plan = _plan(
            sample_video, [_effects({"type": "lut", "params": {"file": name}})], assets=luts
        )
        return _frame(_render(plan, tmp_path / f"{name}.mp4"), 0.5)

    assert _mean_abs_diff(base, with_lut("id.cube")) < 3
    assert _mean_abs_diff(base, with_lut("inv.cube")) > 40


def test_lut_errors(sample_video: Path, tmp_path: Path) -> None:
    command = _effects({"type": "lut", "params": {"file": "falta.cube"}})
    with pytest.raises(RenderError, match="carpeta de LUTs"):
        _plan(sample_video, [command])
    with pytest.raises(RenderError, match="falta la LUT"):
        _plan(sample_video, [command], assets=tmp_path)


def _loudness(path: Path) -> float:
    done = subprocess.run(
        ["ffmpeg", "-nostats", "-i", str(path), "-af", "ebur128", "-f", "null", "-"],
        capture_output=True, text=True, check=True,
    )  # fmt: skip
    return float(re.findall(r"I:\s+(-?\d+\.\d+) LUFS", done.stderr)[-1])


@requires_ffmpeg
def test_loudness_normalization_hits_target(sample_video: Path, tmp_path: Path) -> None:
    plan = _plan(sample_video, [])
    raw = _loudness(_render(plan, tmp_path / "raw.mp4"))
    out = _render(plan, tmp_path / "norm.mp4", loudness_lufs=-23.0)
    assert abs(_loudness(out) - (-23.0)) <= 0.5
    assert abs(raw - (-23.0)) > 0.5  # la prueba distingue de verdad el antes y el después


@requires_ffmpeg
def test_loudness_target_is_validated(sample_video: Path, tmp_path: Path) -> None:
    with pytest.raises(RenderError, match="loudness_lufs"):
        _render(_plan(sample_video, []), tmp_path / "x.mp4", loudness_lufs=3.0)


def _rms(path: Path, start: float, duration: float) -> float:
    done = subprocess.run(
        ["ffmpeg", "-nostats", "-ss", str(start), "-t", str(duration), "-i", str(path), "-af",
         "astats=metadata=0", "-f", "null", "-"],
        capture_output=True, text=True, check=True,
    )  # fmt: skip
    return float(re.findall(r"RMS level dB: (-?\d+\.\d+)", done.stderr)[-1])


@requires_ffmpeg
def test_ducking_lowers_music_under_voice(
    sample_video: Path, sample_audio: Path, tmp_path: Path
) -> None:
    ref = replace(probe_media(str(sample_video)), id="m")
    music = replace(probe_media(str(sample_audio)), id="mu")
    stack = _stack("m")  # A1: voz (tono de 440 Hz), A2: música (330 Hz); el audio de V1 se silencia
    stack.execute(Command("set_track_audio", {"track_id": "V1", "muted": True}))
    stack.execute(Command("insert_clip", {"id": "voz", "track_id": "A1", "media_id": "m",
                                          "start": 0, "source_in": 0, "duration": 50}))  # fmt: skip
    stack.execute(Command("add_track", {"id": "A2", "kind": "audio"}))
    stack.execute(Command("insert_clip", {"id": "mus", "track_id": "A2", "media_id": "mu",
                                          "start": 0, "source_in": 0, "duration": 50}))  # fmt: skip
    plain = build_plan(stack.timeline, SETTINGS, {"m": ref, "mu": music})
    stack.execute(Command("set_track_audio", {"track_id": "A2", "duck_under": "A1"}))
    ducked = build_plan(stack.timeline, SETTINGS, {"m": ref, "mu": music})
    assert "sidechaincompress" in ducked.filtergraph
    assert "sidechaincompress" not in plain.filtergraph
    a = _render(plain, tmp_path / "plain.mp4")
    b = _render(ducked, tmp_path / "ducked.mp4")
    assert _rms(b, 0.2, 0.6) < _rms(a, 0.2, 0.6) - 1.0


@requires_ffmpeg
def test_burned_captions_change_pixels_only_inside_their_window(
    sample_video: Path, tmp_path: Path
) -> None:
    caption = Command("add_caption", {"id": "t", "text": "HOLA MUNDO", "start": 25, "duration": 15,
                                      "style": "title"})  # fmt: skip
    clean = _render(_plan(sample_video, []), tmp_path / "clean.mp4")
    burned_plan = _plan(sample_video, [caption])
    assert burned_plan.ass_content is not None
    burned = _render(burned_plan, tmp_path / "burned.mp4")
    before, inside, after = (
        _mean_abs_diff(_frame(clean, t), _frame(burned, t)) for t in (0.4, 1.2, 1.8)
    )
    assert inside > 2 * max(before, after)  # solo cambia dentro de la ventana (1,0 a 1,6 s)


@requires_ffmpeg
def test_fades_and_animated_blur_render(sample_video: Path, tmp_path: Path) -> None:
    plan = _plan(
        sample_video,
        [
            _effects(
                {"type": "fade_in", "params": {"frames": 10}},
                {"type": "fade_out", "params": {"frames": 10}},
                {
                    "type": "brightness_contrast",
                    "params": {"brightness": {"keyframes": [
                        {"frame": 0, "value": 0, "easing": [0.42, 0, 0.58, 1]},
                        {"frame": 40, "value": 0.3}]}},
                },
                {"type": "blur", "params": {"sigma": 1.5}},
            ),
            Command("set_clip_gain", {"clip_id": "c1", "gain_db": -3}),
        ],
    )  # fmt: skip
    out = _render(plan, tmp_path / "fx.mp4")
    black = _frame(out, 0.0)
    assert sum(black) / len(black) < 12  # el fundido de entrada parte de negro
    assert sum(_frame(out, 1.0)) / (W * H * 3) > 40


@requires_ffmpeg
def test_vertical_reframe_exports_a_portrait_canvas(sample_video: Path, tmp_path: Path) -> None:
    reframe: dict[str, object] = {
        "type": "reframe",
        "params": {"center_x": 0.5, "aspect_w": 9, "aspect_h": 16},
    }
    out = _render(_plan(sample_video, [_effects(reframe)]), tmp_path / "vertical.mp4")
    info = probe_media(str(out))
    assert (info.width, info.height) == (240, 320)  # 9:16, no un 16:9 con barras negras
    plain = _render(_plan(sample_video, []), tmp_path / "plain.mp4")
    assert (probe_media(str(plain)).width, probe_media(str(plain)).height) == (W, H)


def _solid(path: Path, color: str) -> Path:
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c={color}:s=320x240:r=25:d=4",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)], check=True)  # fmt: skip
    return path


@requires_ffmpeg
def test_crossfade_blends_the_outgoing_and_incoming_clips(tmp_path: Path) -> None:
    red, blue = _solid(tmp_path / "r.mp4", "red"), _solid(tmp_path / "b.mp4", "blue")
    stack = CommandStack(Timeline(fps=(25, 1)))
    stack.execute(Command("add_track", {"id": "V1", "kind": "video"}))
    for cid, media, start in (("a", "mr", 0), ("b", "mb", 50)):
        stack.execute(Command("insert_clip", {"id": cid, "track_id": "V1", "media_id": media,
                                              "start": start, "source_in": 0, "duration": 50}))  # fmt: skip
    stack.execute(Command("set_clip_effects", {"clip_id": "b", "effects": [
        {"type": "crossfade", "params": {"frames": 25}}]}))  # fmt: skip
    refs = {
        "mr": replace(probe_media(str(red)), id="mr"),
        "mb": replace(probe_media(str(blue)), id="mb"),
    }
    out = _render(build_plan(stack.timeline, SETTINGS, refs), tmp_path / "x.mp4")

    def rgb(second: float) -> tuple[int, int, int]:
        data = _frame(out, second)
        return data[0], data[1], data[2]

    r0, _, b0 = rgb(1.0)
    assert r0 > 180 > b0  # solo el primero: rojo
    r2, _, b2 = rgb(3.5)
    assert b2 > 150 > r2  # solo el segundo: azul
    rm, _, bm = rgb(2.5)  # a mitad del cruce
    assert rm > 60  # a la vez hay rojo...
    assert bm > 60  # ...y azul
    assert probe_media(str(out)).duration_s == pytest.approx(4.0, abs=0.1)  # sin acortar el total


@requires_ffmpeg
def test_speed_changes_duration_video_and_audio_together(
    sample_video: Path, tmp_path: Path
) -> None:
    normal = _render(_plan(sample_video, []), tmp_path / "normal.mp4")
    fast_plan = _plan(sample_video, [Command("set_clip_speed", {"clip_id": "c1", "speed": 2.0})])
    assert fast_plan.duration_frames == 25  # 50 fotogramas a doble velocidad
    fast = _render(fast_plan, tmp_path / "fast.mp4")
    info = probe_media(str(fast))
    assert info.duration_s == pytest.approx(1.0, abs=0.15)
    assert info.audio_codec is not None
    # a 0.5 s de la salida rápida se ve lo que a 1.0 s del original
    same = _mean_abs_diff(_frame(fast, 0.5), _frame(normal, 1.0))
    other = _mean_abs_diff(_frame(fast, 0.5), _frame(normal, 0.5))
    assert same < other
    slow = _render(
        _plan(sample_video, [Command("set_clip_speed", {"clip_id": "c1", "speed": 0.25})]),
        tmp_path / "slow.mp4",
    )
    assert probe_media(str(slow)).duration_s == pytest.approx(8.0, abs=0.3)  # 0.25x = 4x de largo


@requires_ffmpeg
def test_hsl_band_only_changes_that_color(sample_video: Path, tmp_path: Path) -> None:
    base = _render(_plan(sample_video, [_effects()]), tmp_path / "base.mp4")
    gray: dict[str, object] = {"type": "hsl", "params": {"band": 0, "saturation": -1.0}}
    only_greens: dict[str, object] = {
        "type": "hsl",
        "params": {"band": 3, "saturation": -1.0},
    }  # verdes
    flat = _render(_plan(sample_video, [_effects(gray)]), tmp_path / "gray.mp4")
    partial = _render(_plan(sample_video, [_effects(only_greens)]), tmp_path / "band.mp4")
    assert _frame(flat, 1.0) != _frame(base, 1.0)  # todos los colores a gris
    assert _frame(partial, 1.0) != _frame(flat, 1.0)  # otra banda no es igual a todas


@requires_ffmpeg
def test_color_balance_shifts_the_image(sample_video: Path, tmp_path: Path) -> None:
    base = _render(_plan(sample_video, [_effects()]), tmp_path / "b0.mp4")
    warm: dict[str, object] = {"type": "color_balance", "params": {"mids_r": 0.5, "mids_b": -0.5}}
    out = _render(_plan(sample_video, [_effects(warm)]), tmp_path / "b1.mp4")
    assert _frame(out, 1.0) != _frame(base, 1.0)


@requires_ffmpeg
def test_speed_ramp_exports_the_shortened_duration(sample_video: Path, tmp_path: Path) -> None:
    plan = _plan(sample_video, [Command("speed_ramp", {"clip_id": "c1", "from_speed": 1.0,
                                                       "to_speed": 2.0, "steps": 4})])  # fmt: skip
    out = _render(plan, tmp_path / "ramp.mp4")
    seconds = probe_media(str(out)).duration_s or 0.0
    original = probe_media(str(sample_video)).duration_s or 0.0
    assert 0.5 * original < seconds < 0.95 * original  # más rápido en conjunto, pero no al doble
