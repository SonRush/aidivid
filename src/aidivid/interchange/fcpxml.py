"""FCPXML 1.10 (subconjunto): clips de varias pistas como clips conectados a un hueco (F-26).

Los clips de vídeo van en carriles 1…n y los de audio en -1…-n; la pista original viaja en la
nota del clip. La lectura usa `defusedxml` (sin entidades ni DTD externos).
"""

from __future__ import annotations

import re
import urllib.parse
from collections.abc import Mapping
from fractions import Fraction
from pathlib import PurePath

# nosemgrep: python.lang.security.use-defused-xml.use-defused-xml
from xml.etree import ElementTree as ET  # nosec B405 - solo construye, no analiza

from defusedxml import ElementTree as SafeET  # type: ignore[import-untyped]

from aidivid.core.project import MediaRef
from aidivid.core.timeline import Timeline
from aidivid.interchange.imports import ImportedClip, InterchangeError

MAX_BYTES = 20 * 1024 * 1024
NOTE_RE = re.compile(r"^AIDIVID TRACK: (\S+)$")


def _uri(path: str) -> str:
    try:
        return PurePath(path).as_uri()
    except ValueError:  # ruta sin unidad en Windows: se conserva tal cual
        return "file://" + urllib.parse.quote(path.replace("\\", "/"))


def _t(frames: int, fps: tuple[int, int]) -> str:
    return f"{frames * fps[1]}/{fps[0]}s"


def _frames(text: str | None, fps: tuple[int, int]) -> int:
    if not text or not text.endswith("s"):
        raise InterchangeError(f"tiempo FCPXML no válido: {text!r}")
    try:
        seconds = Fraction(text[:-1])
    except (ValueError, ZeroDivisionError) as exc:
        raise InterchangeError(f"tiempo FCPXML no válido: {text!r}") from exc
    frames = seconds * fps[0] / fps[1]
    if frames.denominator != 1 or frames < 0:
        raise InterchangeError(f"el tiempo {text!r} no cae en un fotograma exacto")
    return int(frames)


def timeline_to_fcpxml(
    timeline: Timeline,
    media: Mapping[str, MediaRef],
    names: Mapping[str, str],
    name: str = "AIDivid",
    size: tuple[int, int] = (1920, 1080),
) -> str:
    fps = timeline.fps
    root = ET.Element("fcpxml", version="1.10")
    resources = ET.SubElement(root, "resources")
    ET.SubElement(resources, "format", id="r1", name="FFVideoFormat", frameDuration=_t(1, fps),
                  width=str(size[0]), height=str(size[1]))  # fmt: skip
    asset_ids: dict[str, str] = {}
    used = [c.media_id for t in timeline.tracks for c in t.clips]
    for n, media_id in enumerate(dict.fromkeys(used), 2):
        ref = media.get(media_id)
        if ref is None:
            continue
        asset_ids[media_id] = f"r{n}"
        seconds = Fraction(ref.duration_s or 0).limit_denominator(1000)
        asset = ET.SubElement(
            resources, "asset", id=f"r{n}", name=names.get(media_id, media_id), start="0s",
            duration=f"{seconds.numerator}/{seconds.denominator}s",
            hasVideo="1" if ref.kind != "audio" else "0",
            hasAudio="1" if ref.audio_codec else "0", format="r1",
        )  # fmt: skip
        ET.SubElement(asset, "media-rep", kind="original-media", src=_uri(ref.path))
    lib = ET.SubElement(root, "library")
    event = ET.SubElement(lib, "event", name=name)
    project = ET.SubElement(event, "project", name=name)
    sequence = ET.SubElement(project, "sequence", format="r1", duration=_t(timeline.duration, fps),
                             tcStart="0s", tcFormat="NDF")  # fmt: skip
    spine = ET.SubElement(sequence, "spine")
    gap = ET.SubElement(
        spine, "gap", name="AIDivid", offset="0s", duration=_t(timeline.duration, fps)
    )
    lanes = {"video": 0, "audio": 0}
    for track in timeline.tracks:
        lanes[track.kind] += 1
        lane = lanes[track.kind] * (1 if track.kind == "video" else -1)
        for clip in track.sorted_clips():
            ref_id = asset_ids.get(clip.media_id)
            if ref_id is None:
                continue
            element = ET.SubElement(
                gap, "asset-clip", ref=ref_id, lane=str(lane), offset=_t(clip.start, fps),
                name=names.get(clip.media_id, clip.media_id), start=_t(clip.source_in, fps),
                duration=_t(clip.duration, fps),
            )  # fmt: skip
            ET.SubElement(element, "note").text = f"AIDIVID TRACK: {track.id}"
    ET.indent(root)
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode") + "\n"


def parse_fcpxml(text: str, fps: tuple[int, int]) -> list[ImportedClip]:
    if len(text) > MAX_BYTES:
        raise InterchangeError("FCPXML demasiado grande")
    try:
        root = SafeET.fromstring(text)
    except Exception as exc:  # defusedxml lanza varios tipos (sintaxis, entidades prohibidas…)
        raise InterchangeError(f"FCPXML no válido: {type(exc).__name__}") from exc
    if root.tag != "fcpxml":
        raise InterchangeError("no es un documento fcpxml")
    assets = {a.get("id", ""): a.get("name", "") for a in root.iter("asset")}
    clips: list[ImportedClip] = []
    for element in root.iter("asset-clip"):
        key = assets.get(element.get("ref", "")) or element.get("name", "")
        lane = int(element.get("lane", "0") or 0)
        note = next((n.text or "" for n in element.findall("note")), "")
        match = NOTE_RE.match(note.strip())
        track = match.group(1) if match else ""
        kind = "audio" if lane < 0 else "video"
        clips.append(
            ImportedClip(
                track_id=track or (f"V{lane}" if lane > 0 else f"A{-lane}" if lane < 0 else "V1"),
                kind=kind,
                media_key=key,
                start=_frames(element.get("offset"), fps),
                source_in=_frames(element.get("start", "0s"), fps),
                duration=_frames(element.get("duration"), fps),
            )
        )
    if not clips:
        raise InterchangeError("el FCPXML no contiene clips")
    return clips
