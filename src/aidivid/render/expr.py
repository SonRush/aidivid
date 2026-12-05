"""Traducción de parámetros animados a expresiones de ffmpeg (variable `t` = segundos del clip)."""

from __future__ import annotations

from itertools import pairwise

from aidivid.core.effects import Animated, ParamValue
from aidivid.core.keyframes import Keyframe, ease

SEGMENTS_PER_CURVE = 12


def _num(value: float) -> str:
    return f"{value:.6f}"


def _points(keyframes: tuple[Keyframe, ...]) -> list[tuple[float, float]]:
    """Puntos (fotograma, valor); las curvas Bézier se muestrean en tramos lineales."""
    points: list[tuple[float, float]] = [(keyframes[0].frame, keyframes[0].value)]
    for a, b in pairwise(keyframes):
        steps = 1 if a.easing is None else SEGMENTS_PER_CURVE
        for step in range(1, steps + 1):
            progress = step / steps
            frame = a.frame + (b.frame - a.frame) * progress
            value = a.value + (b.value - a.value) * ease(progress, a.easing)
            points.append((frame, value))
    return points


def expression(value: ParamValue, fps: tuple[int, int]) -> str:
    """Número fijo o expresión `if(lt(t,..),..)` equivalente a la animación."""
    if not isinstance(value, Animated):
        return _num(value)
    points = _points(value.keyframes)
    seconds = [(f * fps[1] / fps[0], v) for f, v in points]
    if len(seconds) == 1:
        return _num(seconds[0][1])
    tail = _num(seconds[-1][1])
    expr = tail
    for (t0, v0), (t1, v1) in reversed(list(pairwise(seconds))):
        if t1 == t0:
            continue
        lerp = f"{_num(v0)}+({_num(v1 - v0)})*(t-{_num(t0)})/{_num(t1 - t0)}"
        expr = f"if(lt(t,{_num(t1)}),{lerp},{expr})"
    return f"if(lt(t,{_num(seconds[0][0])}),{_num(seconds[0][1])},{expr})"
