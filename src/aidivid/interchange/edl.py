"""EDL CMX3600 (no drop-frame): exportación e importación de cortes y pistas (F-26)."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass

from aidivid.core.errors import AIDividError
from aidivid.core.timeline import Timeline

MAX_EVENTS = 20_000
_EVENT = re.compile(
    r"^(\d{3,6})\s+(\S{1,32})\s+(V|A|AA|B|AA/V|A/V)\s+C\s+"
    r"(\d\d:\d\d:\d\d:\d\d)\s+(\d\d:\d\d:\d\d:\d\d)\s+(\d\d:\d\d:\d\d:\d\d)\s+(\d\d:\d\d:\d\d:\d\d)\s*$"
)
_NAME = re.compile(r"^\*\s*FROM CLIP NAME:\s*(.*?)\s*$")
_TRACK = re.compile(r"^\*\s*AIDIVID TRACK:\s*(\S+)\s*$")


class EdlError(AIDividError):
    """EDL no válida o no representable."""


@dataclass(frozen=True)
class EdlEvent:
    reel: str
    kind: str  # "video" | "audio"
    source_in: int
    source_out: int
    start: int
    end: int
    clip_name: str = ""
    track_id: str = ""

    @property
    def duration(self) -> int:
        return self.end - self.start


def to_tc(frames: int, fps: tuple[int, int]) -> str:
    rate = round(fps[0] / fps[1])
    if frames < 0:
        raise EdlError("tiempo negativo")
    secs, ff = divmod(frames, rate)
    mins, ss = divmod(secs, 60)
    hh, mm = divmod(mins, 60)
    return f"{hh:02d}:{mm:02d}:{ss:02d}:{ff:02d}"


def from_tc(text: str, fps: tuple[int, int]) -> int:
    rate = round(fps[0] / fps[1])
    hh, mm, ss, ff = (int(p) for p in text.split(":"))
    if ff >= rate or mm >= 60 or ss >= 60:
        raise EdlError(f"timecode inválido para {rate} fps: {text}")
    return ((hh * 60 + mm) * 60 + ss) * rate + ff


def reel_name(name: str) -> str:
    """Nombre de carrete: ASCII sin espacios, hasta 8 caracteres (límite de CMX3600)."""
    clean = re.sub(r"[^A-Za-z0-9]", "", name).upper()
    return (clean or "AX")[:8]


def timeline_to_edl(
    timeline: Timeline, media_names: Mapping[str, str], title: str = "AIDIVID"
) -> str:
    """Un evento por clip (vídeo = `V`, audio = `A`); la pista viaja en un comentario."""
    lines = [
        f"TITLE: {re.sub(r'[^A-Za-z0-9 _-]', '', title)[:60] or 'AIDIVID'}",
        "FCM: NON-DROP FRAME",
        "",
    ]
    n = 0
    for track in timeline.tracks:
        for clip in track.sorted_clips():
            n += 1
            if n > MAX_EVENTS:
                raise EdlError("demasiados eventos para una EDL")
            name = media_names.get(clip.media_id, clip.media_id)
            fps = timeline.fps
            tcs = " ".join(
                to_tc(f, fps)
                for f in (clip.source_in, clip.source_in + clip.duration, clip.start, clip.end)
            )
            kind = "V" if track.kind == "video" else "A"
            lines.append(f"{n:03d}  {reel_name(name):<8} {kind:<5} C        {tcs}")
            lines.append(f"* FROM CLIP NAME: {name}")
            lines.append(f"* AIDIVID TRACK: {track.id}")
            lines.append("")
    return "\n".join(lines)


def parse_edl(text: str, fps: tuple[int, int]) -> list[EdlEvent]:
    """Interpreta una EDL CMX3600 (cortes `C`; los efectos/transiciones se rechazan)."""
    events: list[EdlEvent] = []
    pending: EdlEvent | None = None

    def flush() -> None:
        nonlocal pending
        if pending is not None:
            events.append(pending)
            pending = None

    for raw in text.replace("\r\n", "\n").split("\n"):
        line = raw.rstrip()
        match = _EVENT.match(line)
        if match:
            flush()
            if len(events) >= MAX_EVENTS:
                raise EdlError("demasiados eventos")
            _num, reel, kind, s_in, s_out, r_in, r_out = match.groups()
            if kind not in ("V", "A"):
                raise EdlError(f"tipo de pista no soportado: {kind}")
            ev = EdlEvent(reel, "video" if kind == "V" else "audio", from_tc(s_in, fps),
                          from_tc(s_out, fps), from_tc(r_in, fps), from_tc(r_out, fps))  # fmt: skip
            if ev.end <= ev.start or ev.source_out - ev.source_in != ev.duration:
                raise EdlError("evento con duración inconsistente (¿velocidad variable?)")
            pending = ev
            continue
        if re.match(r"^\d{3,6}\s", line):
            raise EdlError("evento no soportado (solo cortes 'C' de una fuente)")
        if pending is None:
            continue
        if (m := _NAME.match(line)) is not None:
            pending = EdlEvent(**{**pending.__dict__, "clip_name": m.group(1)})
        elif (m := _TRACK.match(line)) is not None:
            pending = EdlEvent(**{**pending.__dict__, "track_id": m.group(1)})
    flush()
    if not events:
        raise EdlError("la EDL no contiene eventos")
    return events
