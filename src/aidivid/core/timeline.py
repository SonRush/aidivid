"""Modelo de línea de tiempo inmutable (sin E/S).

Todos los tiempos son **fotogramas enteros a la frecuencia del proyecto** (`fps`), lo que evita
errores de coma flotante. Un clip ocupa `[start, start + duration)` en su pista y toma el medio
desde `source_in` (también en fotogramas del proyecto). Las pistas no admiten solapes.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from itertools import pairwise
from typing import Literal

from aidivid.core.errors import AIDividError

TrackKind = Literal["video", "audio"]


class EditError(AIDividError):
    """La operación de edición no es válida; el estado no cambia."""


@dataclass(frozen=True)
class Clip:
    id: str
    media_id: str
    start: int
    source_in: int
    duration: int

    @property
    def end(self) -> int:
        return self.start + self.duration


@dataclass(frozen=True)
class Track:
    id: str
    kind: TrackKind
    clips: tuple[Clip, ...] = ()

    def sorted_clips(self) -> tuple[Clip, ...]:
        return tuple(sorted(self.clips, key=lambda c: (c.start, c.id)))


@dataclass(frozen=True)
class Marker:
    id: str
    frame: int
    label: str


@dataclass(frozen=True)
class Timeline:
    fps: tuple[int, int] = (30, 1)
    tracks: tuple[Track, ...] = ()
    markers: tuple[Marker, ...] = ()

    # ------------------------------------------------------------------ consultas
    @property
    def duration(self) -> int:
        """Fotogramas hasta el final del último clip de cualquier pista."""
        return max((c.end for t in self.tracks for c in t.clips), default=0)

    def track(self, track_id: str) -> Track:
        found = next((t for t in self.tracks if t.id == track_id), None)
        if found is None:
            raise EditError(f"la pista {track_id!r} no existe")
        return found

    def find_clip(self, clip_id: str) -> tuple[Track, Clip]:
        for track in self.tracks:
            for clip in track.clips:
                if clip.id == clip_id:
                    return track, clip
        raise EditError(f"el clip {clip_id!r} no existe")

    def all_ids(self) -> set[str]:
        ids = {t.id for t in self.tracks} | {m.id for m in self.markers}
        return ids | {c.id for t in self.tracks for c in t.clips}

    # --------------------------------------------------------------- construcción
    def with_track(self, track: Track) -> Timeline:
        return replace(self, tracks=(*self.tracks, track))

    def replace_track(self, track: Track) -> Timeline:
        self.track(track.id)
        return replace(self, tracks=tuple(track if t.id == track.id else t for t in self.tracks))


def validate_clip(clip: Clip) -> None:
    if clip.start < 0:
        raise EditError("el inicio del clip no puede ser negativo")
    if clip.duration < 1:
        raise EditError("la duración del clip debe ser de al menos 1 fotograma")
    if clip.source_in < 0:
        raise EditError("el punto de entrada del medio no puede ser negativo")


def check_no_overlap(clips: tuple[Clip, ...]) -> None:
    ordered = sorted(clips, key=lambda c: c.start)
    for left, right in pairwise(ordered):
        if right.start < left.end:
            raise EditError("los clips se solaparían en la pista")


def with_clips(track: Track, clips: tuple[Clip, ...]) -> Track:
    """Pista con `clips` tras validar cada clip y los solapes."""
    for clip in clips:
        validate_clip(clip)
    check_no_overlap(clips)
    return replace(track, clips=tuple(sorted(clips, key=lambda c: (c.start, c.id))))


def snap_points(timeline: Timeline, *, exclude_clip: str | None = None) -> list[int]:
    """Puntos magnéticos: 0, marcadores y bordes de clips (salvo el excluido)."""
    points = {0, *(m.frame for m in timeline.markers)}
    for track in timeline.tracks:
        for clip in track.clips:
            if clip.id != exclude_clip:
                points.update((clip.start, clip.end))
    return sorted(points)


def snap(frame: int, points: list[int], threshold: int) -> int:
    """Ajusta `frame` al punto más cercano si está a `threshold` fotogramas o menos."""
    best = min(points, key=lambda p: (abs(p - frame), p), default=None)
    if best is not None and abs(best - frame) <= threshold:
        return best
    return frame


def timeline_to_dict(timeline: Timeline) -> dict[str, object]:
    """Representación JSON del timeline (para la API y el diario)."""
    return {
        "fps": {"num": timeline.fps[0], "den": timeline.fps[1]},
        "duration": timeline.duration,
        "tracks": [
            {
                "id": t.id,
                "kind": t.kind,
                "clips": [
                    {
                        "id": c.id,
                        "media_id": c.media_id,
                        "start": c.start,
                        "source_in": c.source_in,
                        "duration": c.duration,
                    }
                    for c in t.sorted_clips()
                ],
            }
            for t in timeline.tracks
        ],
        "markers": [{"id": m.id, "frame": m.frame, "label": m.label} for m in timeline.markers],
    }
