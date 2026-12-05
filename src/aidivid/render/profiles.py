"""Perfiles de exportación y elección de codificador según lo disponible."""

from __future__ import annotations

import re
import subprocess  # nosec B404 - solo ffmpeg con argumentos fijos
from collections.abc import Mapping
from dataclasses import dataclass
from functools import cache

from aidivid.media.tools import find_tool


@dataclass(frozen=True)
class Profile:
    id: str
    label: str
    container: str  # nombre de formato de ffmpeg (-f)
    extension: str
    # (codificador, argumentos), en orden de preferencia: se prueba el primero disponible.
    video: tuple[tuple[str, tuple[str, ...]], ...]
    audio: tuple[str, ...]
    muxer_args: tuple[str, ...] = ()


PROFILES: Mapping[str, Profile] = {
    p.id: p
    for p in (
        Profile(
            "mp4-h264", "MP4 · H.264 + AAC", "mp4", ".mp4",
            (
                ("libx264", ("-crf", "20", "-preset", "medium", "-pix_fmt", "yuv420p")),
                ("h264_nvenc", ("-preset", "p5", "-cq", "23", "-pix_fmt", "yuv420p")),
                ("h264_qsv", ("-global_quality", "23", "-pix_fmt", "nv12")),
                ("h264_amf", ("-quality", "quality", "-rc", "cqp", "-qp_i", "23", "-qp_p", "23")),
                ("h264_mf", ("-b:v", "8M", "-pix_fmt", "yuv420p")),
            ),
            ("-c:a", "aac", "-b:a", "192k"), ("-movflags", "+faststart"),
        ),
        Profile(
            "mp4-h265", "MP4 · H.265 + AAC", "mp4", ".mp4",
            (
                ("libx265", ("-crf", "24", "-preset", "medium", "-pix_fmt", "yuv420p", "-tag:v", "hvc1")),
                ("hevc_nvenc", ("-preset", "p5", "-cq", "26", "-pix_fmt", "yuv420p", "-tag:v", "hvc1")),
                ("hevc_qsv", ("-global_quality", "26", "-pix_fmt", "nv12", "-tag:v", "hvc1")),
                ("hevc_amf", ("-quality", "quality", "-rc", "cqp", "-qp_i", "26", "-qp_p", "26", "-tag:v", "hvc1")),
            ),
            ("-c:a", "aac", "-b:a", "192k"), ("-movflags", "+faststart"),
        ),
        Profile(
            "webm-vp9", "WebM · VP9 + Opus", "webm", ".webm",
            (("libvpx-vp9", ("-crf", "32", "-b:v", "0", "-pix_fmt", "yuv420p", "-row-mt", "1")),
             ("libaom-av1", ("-crf", "34", "-b:v", "0", "-cpu-used", "6", "-pix_fmt", "yuv420p"))),
            ("-c:a", "libopus", "-b:a", "128k"),
        ),
        Profile(
            "mov-prores", "MOV · ProRes 422 HQ + PCM", "mov", ".mov",
            (("prores_ks", ("-profile:v", "3", "-pix_fmt", "yuv422p10le")),),
            ("-c:a", "pcm_s16le"),
        ),
    )
}  # fmt: skip


@cache
def available_encoders(ffmpeg: str | None = None) -> frozenset[str]:
    """Codificadores de vídeo que declara el ffmpeg en uso."""
    exe = ffmpeg or find_tool("ffmpeg")
    done = subprocess.run(  # noqa: S603  # nosec B603 - lista fija, sin shell
        [exe, "-hide_banner", "-encoders"],
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
        stdin=subprocess.DEVNULL,
    )
    names: set[str] = set()
    for line in done.stdout.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0].startswith("V"):
            names.add(parts[1])
    return frozenset(names)


@cache
def ffmpeg_major(ffmpeg: str | None = None) -> int:
    """Versión mayor de ffmpeg (0 si no se puede determinar o es una compilación git)."""
    exe = ffmpeg or find_tool("ffmpeg")
    done = subprocess.run(  # noqa: S603  # nosec B603 - lista fija, sin shell
        [exe, "-version"],
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
        stdin=subprocess.DEVNULL,
    )
    match = re.search(r"version n?(\d+)\.", done.stdout)
    return int(match.group(1)) if match else 0


def candidate_encoders(
    profile: Profile, available: frozenset[str]
) -> list[tuple[str, tuple[str, ...]]]:
    """Codificadores del perfil presentes en este ffmpeg, en orden de preferencia."""
    return [(name, args) for name, args in profile.video if name in available]
