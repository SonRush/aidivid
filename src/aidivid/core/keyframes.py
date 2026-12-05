"""Fotogramas clave con interpolación lineal o curva de Bézier cúbica (estilo CSS)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise

from aidivid.core.errors import AIDividError

Easing = tuple[float, float, float, float] | None  # None = lineal; (x1, y1, x2, y2)


class KeyframeError(AIDividError):
    """Fotogramas clave inválidos."""


@dataclass(frozen=True)
class Keyframe:
    frame: int
    value: float
    easing: Easing = None  # curva del tramo que SALE de este fotograma clave


def _bezier(p1: float, p2: float, s: float) -> float:
    """Coordenada de la curva cúbica con extremos 0 y 1 y controles p1, p2 en el parámetro s."""
    inv = 1 - s
    return 3 * inv * inv * s * p1 + 3 * inv * s * s * p2 + s * s * s


def ease(progress: float, curve: Easing) -> float:
    """Aplica la curva a `progress` en [0, 1] (resuelve x(s)=progress por bisección)."""
    if curve is None or progress <= 0.0:
        return max(progress, 0.0) if curve is None else 0.0
    if progress >= 1.0:
        return 1.0
    x1, y1, x2, y2 = curve
    lo, hi = 0.0, 1.0
    for _ in range(40):
        mid = (lo + hi) / 2
        if _bezier(x1, x2, mid) < progress:
            lo = mid
        else:
            hi = mid
    return _bezier(y1, y2, (lo + hi) / 2)


def validate(keyframes: Sequence[Keyframe]) -> None:
    if not keyframes:
        raise KeyframeError("se necesita al menos un fotograma clave")
    frames = [k.frame for k in keyframes]
    if frames != sorted(set(frames)):
        raise KeyframeError("los fotogramas clave deben estar ordenados y sin repetir")
    if frames[0] < 0:
        raise KeyframeError("un fotograma clave no puede ser negativo")
    for k in keyframes:
        if k.easing is not None:
            x1, _, x2, _ = k.easing
            if not (0.0 <= x1 <= 1.0 and 0.0 <= x2 <= 1.0):
                raise KeyframeError("los controles x de la curva deben estar en [0, 1]")


def evaluate(keyframes: Sequence[Keyframe], frame: float) -> float:
    """Valor en `frame`: constante antes del primero y después del último."""
    validate(keyframes)
    if frame <= keyframes[0].frame:
        return keyframes[0].value
    if frame >= keyframes[-1].frame:
        return keyframes[-1].value
    for a, b in pairwise(keyframes):
        if a.frame <= frame <= b.frame:
            progress = (frame - a.frame) / (b.frame - a.frame)
            return a.value + (b.value - a.value) * ease(progress, a.easing)
    raise AssertionError("inalcanzable")  # pragma: no cover
