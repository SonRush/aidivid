"""Quitar silencios y muletillas (F-14): detección, propuesta de cortes y aplicación segura."""

from __future__ import annotations

import re
import subprocess  # nosec B404 - solo ffmpeg con argumentos fijos
from collections.abc import Sequence
from fractions import Fraction

from aidivid.ai.providers import Word
from aidivid.core.commands import Command
from aidivid.core.errors import AIDividError
from aidivid.core.timeline import EditError, Timeline

Interval = tuple[float, float]
FILLERS = frozenset(
    {"eh", "em", "emm", "mm", "mmm", "um", "uh", "uhm", "hmm", "este", "pues", "eeh", "ehh", "erm"}
)
_START = re.compile(r"silence_start:\s*(-?\d+(?:\.\d+)?)")
_END = re.compile(r"silence_end:\s*(-?\d+(?:\.\d+)?)")


class SilenceError(AIDividError):
    """No se pudo analizar el silencio."""


def parse_silencedetect(stderr: str, media_duration: float | None = None) -> list[Interval]:
    """Extrae intervalos (inicio, fin) de la salida de `silencedetect`."""
    starts = [float(m) for m in _START.findall(stderr)]
    ends = [float(m) for m in _END.findall(stderr)]
    out: list[Interval] = []
    for n, start in enumerate(starts):
        if n < len(ends):
            end = ends[n]
        elif media_duration is not None:
            end = media_duration  # silencio hasta el final del medio
        else:
            continue
        if end > start:
            out.append((max(start, 0.0), end))
    return out


def detect_silences(
    ffmpeg: str,
    path: str,
    threshold_db: float = -35.0,
    min_silence_s: float = 0.5,
    duration: float | None = None,
) -> list[Interval]:
    if not -90.0 <= threshold_db <= -10.0 or not 0.1 <= min_silence_s <= 30.0:
        raise SilenceError("umbral o duración mínima fuera de rango")
    done = subprocess.run(  # noqa: S603  # nosec B603 - lista fija, sin shell
        [ffmpeg, "-hide_banner", "-nostdin", "-protocol_whitelist", "file", "-i", path,
         "-vn", "-af", f"silencedetect=noise={threshold_db}dB:d={min_silence_s}",
         "-f", "null", "-"],
        capture_output=True, text=True, timeout=3600, check=False, stdin=subprocess.DEVNULL,
    )  # fmt: skip
    if done.returncode != 0:
        raise SilenceError("ffmpeg no pudo analizar el audio")
    return parse_silencedetect(done.stderr, duration)


def filler_intervals(words: Sequence[Word], pad_s: float = 0.02) -> list[Interval]:
    """Intervalos de las muletillas halladas en una transcripción con marcas de palabra."""
    return [
        (max(w.start - pad_s, 0.0), w.end + pad_s)
        for w in words
        if w.text.strip(" .,;:!?¡¿").lower() in FILLERS
    ]


def _frames(seconds: float, fps: tuple[int, int]) -> int:
    return round(Fraction(seconds).limit_denominator(100_000) * fps[0] / fps[1])


to_frames = _frames  # público: lo usan el planificador y la edición por transcripción


def cut_commands(
    timeline: Timeline,
    clip_id: str,
    intervals: Sequence[Interval],
    *,
    keep_s: float = 0.15,
    min_cut_frames: int = 5,
    prefix: str = "ai",
) -> list[Command]:
    """Comandos que quitan (con cierre de hueco) los intervalos de un clip.

    Cada intervalo se recorta `keep_s` por ambos lados para dejar respiro (el corte cae dentro
    del silencio, lejos de la voz). Se procesa de atrás hacia delante para no mover posiciones.
    """
    track, clip = timeline.find_clip(clip_id)
    del track
    if clip.speed != 1.0:
        raise EditError("quitar silencios no admite clips con velocidad distinta de 1")
    fps = timeline.fps
    cuts: list[tuple[int, int]] = []
    for start_s, end_s in sorted(intervals):
        a = clip.start + _frames(start_s + keep_s, fps) - clip.source_in
        b = clip.start + _frames(end_s - keep_s, fps) - clip.source_in
        a, b = max(a, clip.start), min(b, clip.end)
        if b - a >= min_cut_frames and (not cuts or a >= cuts[-1][1]):
            cuts.append((a, b))
    commands: list[Command] = []
    current_end = clip.end
    for n, (a, b) in reversed(list(enumerate(cuts))):
        mid = f"{prefix}-{n}-m"
        if b < current_end:
            commands.append(
                Command("split_clip", {"clip_id": clip_id, "at": b, "new_id": f"{prefix}-{n}-r"})
            )
        if a > clip.start:
            commands.append(Command("split_clip", {"clip_id": clip_id, "at": a, "new_id": mid}))
            commands.append(Command("delete_clip", {"clip_id": mid, "ripple": True}))
        else:
            commands.append(Command("delete_clip", {"clip_id": clip_id, "ripple": True}))
            break  # el clip original desaparece: no quedan cortes anteriores
        current_end = a
    return commands
