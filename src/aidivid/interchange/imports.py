"""Conversión de clips importados (EDL/FCPXML) en comandos del timeline, para revisarlos."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from aidivid.core.commands import Command
from aidivid.core.errors import AIDividError
from aidivid.core.timeline import Timeline


class InterchangeError(AIDividError):
    """No se pudo importar el contenido."""


@dataclass(frozen=True)
class ImportedClip:
    track_id: str
    kind: str  # "video" | "audio"
    media_key: str  # nombre o ruta con la que se enlaza al medio del proyecto
    start: int
    source_in: int
    duration: int
    speed: float = 1.0


def build_commands(
    timeline: Timeline,
    clips: Iterable[ImportedClip],
    resolve: Mapping[str, str],
    *,
    prefix: str = "imp",
) -> list[Command]:
    """Crea pistas e inserta clips; `resolve` convierte `media_key` en un id de medio."""
    commands: list[Command] = []
    existing = {t.id: t.kind for t in timeline.tracks}
    taken = timeline.all_ids()
    created: dict[str, str] = {}
    for n, clip in enumerate(clips, 1):
        media_id = resolve.get(clip.media_key)
        if media_id is None:
            raise InterchangeError(f"el medio {clip.media_key!r} no está en el proyecto")
        track_id = clip.track_id or ("V1" if clip.kind == "video" else "A1")
        if existing.get(track_id) not in (None, clip.kind):
            raise InterchangeError(f"la pista {track_id!r} ya existe con otro tipo")
        if track_id not in existing and track_id not in created:
            if track_id in taken:
                raise InterchangeError(f"el identificador {track_id!r} ya está en uso")
            commands.append(Command("add_track", {"id": track_id, "kind": clip.kind}))
            created[track_id] = clip.kind
        clip_id = f"{prefix}-{n}"
        while clip_id in taken:
            clip_id += "x"
        taken.add(clip_id)
        args: dict[str, object] = {
            "id": clip_id,
            "track_id": track_id,
            "media_id": media_id,
            "start": clip.start,
            "source_in": clip.source_in,
            "duration": clip.duration,
        }
        if clip.speed != 1.0:
            args["speed"] = clip.speed
        commands.append(Command("insert_clip", args))
    if not commands:
        raise InterchangeError("no hay clips que importar")
    return commands
