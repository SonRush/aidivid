"""Reencuadre automático (F-21): del recorrido de un sujeto a fotogramas clave del recorte.

El detector (YuNet, en `faces.py`) es un proveedor opcional; aquí solo está la parte
determinista: suavizado con zona muerta y reducción a pocos fotogramas clave.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from aidivid.core.commands import Command

MAX_KEYFRAMES = 60


@dataclass(frozen=True)
class Detection:
    time_s: float  # tiempo del medio
    center_x: float  # 0..1 respecto al ancho del fotograma


class SubjectDetector(Protocol):
    def track(
        self, path: str, width: int, height: int, every_s: float = 0.5
    ) -> list[Detection]: ...


def smooth_path(
    detections: Sequence[Detection], dead_zone: float = 0.04, alpha: float = 0.35
) -> list[Detection]:
    """Suavizado exponencial con zona muerta: la cámara no se mueve por micro-vaivenes."""
    out: list[Detection] = []
    current: float | None = None
    for d in sorted(detections, key=lambda d: d.time_s):
        x = min(max(d.center_x, 0.0), 1.0)
        if current is None:
            current = x
        elif abs(x - current) > dead_zone:
            current += alpha * (x - current)
        out.append(Detection(d.time_s, current))
    return out


def to_keyframes(
    path: Sequence[Detection],
    fps: tuple[int, int],
    source_in: int,
    duration: int,
    speed: float = 1.0,
) -> list[dict[str, object]]:
    """Fotogramas clave (relativos al clip) con interpolación suave; limitados a MAX_KEYFRAMES."""
    frames: list[tuple[int, float]] = []
    for d in path:
        frame = round((d.time_s * fps[0] / fps[1] - source_in) / speed)
        if 0 <= frame < duration and (not frames or frame > frames[-1][0]):
            frames.append((frame, round(d.center_x, 4)))
    if not frames:
        return []
    step = max(1, -(-len(frames) // MAX_KEYFRAMES))
    kept = frames[::step]
    if kept[-1] != frames[-1]:
        kept.append(frames[-1])
    return [{"frame": f, "value": v, "easing": [0.42, 0.0, 0.58, 1.0]} for f, v in kept[:-1]] + [
        {"frame": kept[-1][0], "value": kept[-1][1]}
    ]


def reframe_command(
    clip_id: str,
    keyframes: list[dict[str, object]],
    aspect: tuple[int, int] = (9, 16),
    existing: Sequence[dict[str, object]] = (),
) -> Command:
    """Comando que añade (o sustituye) el efecto `reframe` del clip."""
    center: object = keyframes[0]["value"] if len(keyframes) == 1 else {"keyframes": keyframes}
    effect = {
        "type": "reframe",
        "params": {"center_x": center, "aspect_w": aspect[0], "aspect_h": aspect[1]},
    }
    kept = [e for e in existing if e.get("type") != "reframe"]
    return Command("set_clip_effects", {"clip_id": clip_id, "effects": [*kept, effect]})


def coverage(
    subject: Sequence[Detection],
    crop: Sequence[Detection],
    aspect: tuple[int, int],
    src: tuple[int, int],
) -> float:
    """Fracción de muestras en que el sujeto cae dentro del recorte (criterio F-21 ≥ 95 %)."""
    if not subject:
        return 1.0
    width = min(1.0, (src[1] * aspect[0] / aspect[1]) / src[0])  # ancho del recorte, normalizado
    inside = 0
    for s in subject:
        cx = min(crop, key=lambda c: abs(c.time_s - s.time_s)).center_x
        left = min(max(cx - width / 2, 0.0), 1.0 - width)
        inside += left <= s.center_x <= left + width
    return inside / len(subject)
