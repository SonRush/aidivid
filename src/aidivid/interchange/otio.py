"""Conversión entre el timeline del dominio y OpenTimelineIO (archivo `project.otio`)."""

from __future__ import annotations

from typing import Any

import opentimelineio as otio

from aidivid.core.errors import ProjectError
from aidivid.core.timeline import Clip, Marker, Timeline, Track, TrackKind

META = "aidivid"
MEDIA_URL = "aidivid:media/"


def _rt(frames: int, rate: float) -> otio.opentime.RationalTime:
    return otio.opentime.RationalTime(frames, rate)


def timeline_to_otio(timeline: Timeline, name: str = "AIDivid") -> str:
    """Serializa a JSON de OTIO (los ids y la frecuencia exacta van en metadatos)."""
    num, den = timeline.fps
    rate = num / den
    otl = otio.schema.Timeline(name=name)
    otl.metadata[META] = {"fps": [num, den]}
    for track in timeline.tracks:
        kind = otio.schema.TrackKind.Video if track.kind == "video" else otio.schema.TrackKind.Audio
        otio_track = otio.schema.Track(name=track.id, kind=kind)
        otio_track.metadata[META] = {"id": track.id}
        cursor = 0
        for clip in track.sorted_clips():
            if clip.start > cursor:
                gap = otio.schema.Gap(
                    source_range=otio.opentime.TimeRange(
                        _rt(0, rate), _rt(clip.start - cursor, rate)
                    )
                )
                otio_track.append(gap)
            item = otio.schema.Clip(
                name=clip.id,
                media_reference=otio.schema.ExternalReference(target_url=MEDIA_URL + clip.media_id),
                source_range=otio.opentime.TimeRange(
                    _rt(clip.source_in, rate), _rt(clip.duration, rate)
                ),
            )
            item.metadata[META] = {"id": clip.id, "media_id": clip.media_id}
            otio_track.append(item)
            cursor = clip.end
        otl.tracks.append(otio_track)
    for marker in timeline.markers:
        m = otio.schema.Marker(
            name=marker.label,
            marked_range=otio.opentime.TimeRange(_rt(marker.frame, rate), _rt(0, rate)),
        )
        m.metadata[META] = {"id": marker.id}
        otl.tracks.markers.append(m)
    return str(otio.adapters.write_to_string(otl, "otio_json"))


def otio_to_timeline(text: str) -> Timeline:
    """Lee el JSON de OTIO escrito por `timeline_to_otio`; lanza `ProjectError` si no encaja."""
    try:
        otl = otio.adapters.read_from_string(text, "otio_json")
    except Exception as exc:  # OTIO lanza tipos variados con entrada corrupta
        raise ProjectError("project.otio no es un OTIO válido") from exc
    if not isinstance(otl, otio.schema.Timeline):
        raise ProjectError("project.otio no contiene una línea de tiempo")
    meta: dict[str, Any] = dict(otl.metadata.get(META, {}))
    fps_raw = list(meta.get("fps", [30, 1]))
    if len(fps_raw) != 2:
        raise ProjectError("project.otio: frecuencia inválida")
    fps = (int(fps_raw[0]), int(fps_raw[1]))
    tracks: list[Track] = []
    for otio_track in otl.tracks:
        clips: list[Clip] = []
        cursor = 0
        for child in otio_track:
            duration = round(child.source_range.duration.value)
            if isinstance(child, otio.schema.Clip):
                info = dict(child.metadata.get(META, {}))
                clips.append(
                    Clip(
                        id=str(info["id"]),
                        media_id=str(info["media_id"]),
                        start=cursor,
                        source_in=round(child.source_range.start_time.value),
                        duration=duration,
                    )
                )
            cursor += duration
        info = dict(otio_track.metadata.get(META, {}))
        kind: TrackKind = "video" if otio_track.kind == otio.schema.TrackKind.Video else "audio"
        tracks.append(Track(id=str(info.get("id", otio_track.name)), kind=kind, clips=tuple(clips)))
    markers = tuple(
        Marker(
            id=str(dict(m.metadata.get(META, {})).get("id", m.name)),
            frame=round(m.marked_range.start_time.value),
            label=m.name,
        )
        for m in otl.tracks.markers
    )
    return Timeline(fps=fps, tracks=tuple(tracks), markers=markers)
