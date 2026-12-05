"""Ejecución de la exportación: proceso `ffmpeg` con progreso, cancelación y verificación."""

from __future__ import annotations

import json
import os
import subprocess  # nosec B404 - solo ffmpeg/ffprobe con argumentos fijos
import tempfile
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from aidivid.media.tools import find_tool
from aidivid.render.errors import RenderError
from aidivid.render.plan import RenderPlan
from aidivid.render.profiles import Profile, available_encoders, candidate_encoders, ffmpeg_major

Progress = Callable[[float], None]
STDERR_LIMIT = 4000


@dataclass(frozen=True)
class ExportResult:
    path: Path
    encoder: str
    duration_s: float
    video_codec: str
    audio_codec: str | None


class ExportCancelledError(RenderError):
    """El usuario canceló la exportación."""


def build_args(
    plan: RenderPlan,
    profile: Profile,
    encoder: tuple[str, tuple[str, ...]],
    script: Path,
    output: Path,
    ffmpeg: str,
    *,
    modern_script_option: bool = True,
) -> list[str]:
    """Argumentos de ffmpeg; la cadena de filtros va en un archivo (sin límite de línea)."""
    args = [ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-progress", "pipe:1", "-nostats"]
    for item in plan.inputs:
        args += ["-protocol_whitelist", "file"]
        if item.is_image:
            args += ["-loop", "1", "-framerate", f"{plan.fps[0]}/{plan.fps[1]}"]
            args += ["-t", f"{item.seconds:.6f}"]
        args += ["-i", item.path]
    # ffmpeg >= 7 usa `-/filter_complex <archivo>`; `-filter_complex_script` se retiró en la 9.
    option = "-/filter_complex" if modern_script_option else "-filter_complex_script"
    args += [option, str(script)]
    args += ["-map", f"[{plan.video_label}]", "-map", f"[{plan.audio_label}]"]
    args += ["-c:v", encoder[0], *encoder[1], *profile.audio, *profile.muxer_args]
    args += ["-r", f"{plan.fps[0]}/{plan.fps[1]}", "-t", f"{plan.duration_s:.6f}"]
    args += ["-f", profile.container, str(output)]
    return args


def _drain(stream: object, sink: list[str]) -> None:
    for line in stream:  # type: ignore[attr-defined]
        if sum(map(len, sink)) < STDERR_LIMIT:
            sink.append(line)


def _run_one(
    args: list[str], total_us: float, on_progress: Progress, cancel: threading.Event
) -> tuple[int, str]:
    proc = subprocess.Popen(  # noqa: S603  # nosec B603 - lista fija, sin shell
        args,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        stdin=subprocess.DEVNULL,
        text=True,
    )
    errors: list[str] = []
    if proc.stdout is None or proc.stderr is None:  # pragma: no cover
        raise RenderError("no se pudo leer la salida de ffmpeg")
    reader = threading.Thread(target=_drain, args=(proc.stderr, errors), daemon=True)
    reader.start()
    watcher_done = threading.Event()

    def watch() -> None:
        while not watcher_done.wait(0.1):
            if cancel.is_set():
                proc.terminate()
                return

    threading.Thread(target=watch, daemon=True).start()
    for line in proc.stdout:
        key, _, value = line.strip().partition("=")
        if key == "out_time_us" and value.isdigit():
            on_progress(min(int(value) / total_us, 0.999))
    code = proc.wait()
    watcher_done.set()
    reader.join(timeout=2)
    return code, "".join(errors).strip()


def probe_output(path: Path) -> tuple[float, str, str | None]:
    done = subprocess.run(  # noqa: S603  # nosec B603 - lista fija, sin shell
        [find_tool("ffprobe"), "-v", "error", "-print_format", "json", "-show_format",
         "-show_streams", str(path)],
        capture_output=True, text=True, timeout=30, check=False, stdin=subprocess.DEVNULL,
    )  # fmt: skip
    if done.returncode != 0:
        raise RenderError("el archivo exportado no se puede leer")
    data = json.loads(done.stdout)
    streams = data["streams"]
    video = next((s["codec_name"] for s in streams if s["codec_type"] == "video"), None)
    audio = next((s["codec_name"] for s in streams if s["codec_type"] == "audio"), None)
    if video is None:
        raise RenderError("el archivo exportado no tiene vídeo")
    return float(data["format"]["duration"]), str(video), audio


def export(
    plan: RenderPlan,
    profile: Profile,
    output: Path,
    *,
    on_progress: Progress = lambda _p: None,
    cancel: threading.Event | None = None,
    ffmpeg: str | None = None,
) -> ExportResult:
    """Exporta con el primer codificador que funcione; verifica duración con ffprobe."""
    cancel = cancel or threading.Event()
    exe = ffmpeg or find_tool("ffmpeg")
    candidates = candidate_encoders(profile, available_encoders(exe))
    if not candidates:
        raise RenderError(
            f"este ffmpeg no tiene ningún codificador para el perfil {profile.id!r}; "
            "usa otro perfil o el FFmpeg completo"
        )
    part = output.with_name(output.name + ".part")
    failures: list[str] = []
    with tempfile.TemporaryDirectory(prefix="aidivid-render-") as tmp:
        script = Path(tmp) / "graph.txt"
        script.write_text(plan.filtergraph, encoding="utf-8")
        for encoder in candidates:
            args = build_args(
                plan, profile, encoder, script, part, exe,
                modern_script_option=ffmpeg_major(exe) == 0 or ffmpeg_major(exe) >= 7,
            )  # fmt: skip
            code, stderr = _run_one(args, plan.duration_s * 1_000_000, on_progress, cancel)
            if cancel.is_set():
                part.unlink(missing_ok=True)
                raise ExportCancelledError("exportación cancelada")
            if code == 0 and part.is_file():
                break
            part.unlink(missing_ok=True)
            failures.append(f"{encoder[0]}: {stderr.splitlines()[-1] if stderr else code}")
        else:
            raise RenderError("falló la exportación: " + " | ".join(failures))
    duration, video_codec, audio_codec = probe_output(part)
    tolerance = 2 * plan.fps[1] / plan.fps[0]
    if abs(duration - plan.duration_s) > tolerance:
        part.unlink(missing_ok=True)
        raise RenderError(f"duración inesperada: {duration:.3f} s frente a {plan.duration_s:.3f} s")
    os.replace(part, output)
    on_progress(1.0)
    return ExportResult(output, encoder[0], duration, video_codec, audio_codec)
