"""Control de calidad previo a exportar (F-28): medios que faltan, negros y saturación."""

from __future__ import annotations

import re
import subprocess  # nosec B404 - solo ffmpeg con argumentos fijos
from collections.abc import Mapping
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

from aidivid.core.project import MediaRef
from aidivid.core.timeline import Timeline

MIN_BLACK_S = 0.5
CLIP_DB = -0.1
_BLACK = re.compile(r"black_start:(\d+(?:\.\d+)?)\s+black_end:(\d+(?:\.\d+)?)")
_MAX_VOL = re.compile(r"max_volume:\s*(-?\d+(?:\.\d+)?) dB")


@dataclass(frozen=True)
class Issue:
    severity: str  # "error" | "warning"
    code: str
    message: str
    clip_id: str | None = None


def parse_blackdetect(stderr: str) -> list[tuple[float, float]]:
    return [(float(a), float(b)) for a, b in _BLACK.findall(stderr)]


def parse_max_volume(stderr: str) -> float | None:
    found = _MAX_VOL.findall(stderr)
    return float(found[-1]) if found else None


def _run(ffmpeg: str, path: str, start_s: float, dur_s: float, vf: str, af: str) -> str:
    args = [ffmpeg, "-hide_banner", "-nostdin", "-protocol_whitelist", "file",
            "-ss", f"{start_s:.3f}", "-t", f"{dur_s:.3f}", "-i", path]  # fmt: skip
    args += ["-vf", vf, "-an"] if vf else ["-af", af, "-vn"]
    args += ["-f", "null", "-"]
    done = subprocess.run(  # noqa: S603  # nosec B603 - lista fija, sin shell
        args, capture_output=True, text=True, timeout=3600, check=False, stdin=subprocess.DEVNULL
    )
    return done.stderr


def _clip_issues(
    clip_id: str, ref: MediaRef, video: bool, muted: bool, start: float, length: float, ffmpeg: str
) -> list[Issue]:
    issues: list[Issue] = []
    if video and ref.kind == "video":
        out = _run(ffmpeg, ref.path, start, length, f"blackdetect=d={MIN_BLACK_S}:pix_th=0.05", "")
        issues += [
            Issue(
                "warning",
                "black_frames",
                f"Fotogramas negros de {a:.1f}s a {b:.1f}s en {clip_id}",
                clip_id,
            )
            for a, b in parse_blackdetect(out)
        ]
    if ref.audio_codec and not muted:
        peak = parse_max_volume(_run(ffmpeg, ref.path, start, length, "", "volumedetect"))
        if peak is not None and peak >= CLIP_DB:
            message = f"Audio saturado en {clip_id} (pico {peak:.1f} dB)"
            issues.append(Issue("warning", "audio_clipping", message, clip_id))
    return issues


def check_timeline(timeline: Timeline, media: Mapping[str, MediaRef], ffmpeg: str) -> list[Issue]:
    if timeline.duration < 1:
        return [Issue("error", "empty", "La línea de tiempo está vacía")]
    issues: list[Issue] = []
    fps = timeline.fps
    for track in timeline.tracks:
        for clip in track.sorted_clips():
            ref = media.get(clip.media_id)
            if ref is None or not Path(ref.path).is_file():
                message = f"Falta el medio del clip {clip.id}"
                issues.append(Issue("error", "missing_media", message, clip.id))
                continue
            start = float(Fraction(clip.source_in * fps[1], fps[0]))
            length = float(Fraction(clip.source_span * fps[1], fps[0]))
            end = start + length
            if ref.kind != "image" and ref.duration_s is not None and end > ref.duration_s + 0.1:
                message = (
                    f"El clip {clip.id} pide hasta {end:.1f}s pero el medio dura "
                    f"{ref.duration_s:.1f}s (fuera de rango)"
                )
                issues.append(Issue("error", "out_of_range", message, clip.id))
                continue
            issues += _clip_issues(
                clip.id, ref, track.kind == "video", track.muted, start, length, ffmpeg
            )
    return issues
