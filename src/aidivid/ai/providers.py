"""Interfaces de proveedores de IA local y utilidades de transcripción (F-13).

Los proveedores reales (faster-whisper, un LLM local) son opcionales: sin ellos el producto
sigue funcionando y `doctor` explica qué falta. Aquí solo hay contratos y datos puros.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Protocol

from aidivid.core.errors import AIDividError


class AIUnavailableError(AIDividError):
    """No hay un proveedor o modelo instalado para la función pedida."""


@dataclass(frozen=True)
class Word:
    text: str
    start: float  # segundos en el tiempo del medio
    end: float


@dataclass(frozen=True)
class Segment:
    text: str
    start: float
    end: float
    words: tuple[Word, ...] = ()


class Transcriber(Protocol):
    """Convierte un archivo de audio/vídeo en segmentos con marcas de palabra."""

    def transcribe(self, path: Path, language: str | None = None) -> list[Segment]: ...


class LLM(Protocol):
    """Modelo de lenguaje local: recibe un texto y devuelve texto (nunca ejecuta nada)."""

    def complete(self, system: str, user: str) -> str: ...


class FakeTranscriber:
    """Transcriptor determinista para pruebas."""

    def __init__(self, segments: Sequence[Segment]) -> None:
        self._segments = list(segments)

    def transcribe(self, path: Path, language: str | None = None) -> list[Segment]:
        del path, language
        return list(self._segments)


def _stamp(seconds: float, sep: str) -> str:
    total_ms = round(Fraction(seconds).limit_denominator(1000) * 1000)
    hours, rest = divmod(total_ms, 3_600_000)
    minutes, rest = divmod(rest, 60_000)
    secs, millis = divmod(rest, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}{sep}{millis:03d}"


def to_srt(segments: Sequence[Segment]) -> str:
    out = []
    for n, seg in enumerate(segments, 1):
        out.append(
            f"{n}\n{_stamp(seg.start, ',')} --> {_stamp(seg.end, ',')}\n{seg.text.strip()}\n"
        )
    return "\n".join(out)


def to_vtt(segments: Sequence[Segment]) -> str:
    body = "\n".join(
        f"{_stamp(s.start, '.')} --> {_stamp(s.end, '.')}\n{s.text.strip()}\n" for s in segments
    )
    return "WEBVTT\n\n" + body
