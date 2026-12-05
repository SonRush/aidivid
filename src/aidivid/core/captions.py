"""Lectura de subtítulos SRT y WebVTT a fotogramas del proyecto (sin E/S)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from fractions import Fraction

from aidivid.core.errors import AIDividError

MAX_CAPTIONS = 5000
MAX_TEXT = 500
_TIME = re.compile(r"(?:(\d+):)?(\d{1,2}):(\d{2})[.,](\d{1,3})")
_ARROW = re.compile(r"^\s*(\S+)\s*-->\s*(\S+)")


class CaptionError(AIDividError):
    """Subtítulos inválidos."""


@dataclass(frozen=True)
class RawCaption:
    start: int
    duration: int
    text: str


def _seconds(token: str) -> Fraction:
    match = _TIME.fullmatch(token)
    if match is None:
        raise CaptionError(f"marca de tiempo inválida: {token!r}")
    hours, minutes, seconds, millis = match.groups()
    return (
        int(hours or 0) * 3600
        + int(minutes) * 60
        + int(seconds)
        + Fraction(int(millis.ljust(3, "0")), 1000)
    )


def parse_captions(text: str, fps: tuple[int, int]) -> list[RawCaption]:
    """Interpreta SRT o VTT (detectado por contenido). Devuelve inicio y duración en fotogramas."""
    blocks = re.split(r"\n\s*\n", text.replace("\r\n", "\n").replace("\r", "\n").strip())
    out: list[RawCaption] = []
    for block in blocks:
        lines = [ln for ln in block.split("\n") if ln.strip()]
        index = next((i for i, ln in enumerate(lines) if _ARROW.match(ln)), None)
        if index is None:
            continue  # cabecera WEBVTT, NOTE, etc.
        arrow = _ARROW.match(lines[index])
        if arrow is None:  # pragma: no cover - garantizado por la búsqueda anterior
            continue
        start_s, end_s = _seconds(arrow.group(1)), _seconds(arrow.group(2))
        if end_s <= start_s:
            raise CaptionError("un subtítulo termina antes de empezar")
        body = re.sub(r"<[^>]+>", "", "\n".join(lines[index + 1 :])).strip()
        if not body:
            continue
        if len(body) > MAX_TEXT:
            raise CaptionError("un subtítulo supera el largo máximo")
        start = round(start_s * fps[0] / fps[1])
        end = max(round(end_s * fps[0] / fps[1]), start + 1)
        out.append(RawCaption(start, end - start, body))
        if len(out) > MAX_CAPTIONS:
            raise CaptionError("demasiados subtítulos")
    if not out:
        raise CaptionError("no se encontraron subtítulos")
    return out
