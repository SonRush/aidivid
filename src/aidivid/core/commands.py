"""Comandos de edición reversibles (patrón Command) y pila de deshacer/rehacer.

Un comando es una función pura `Timeline -> Timeline` descrita por datos (serializable para el
diario de recuperación). Como el estado es inmutable, deshacer es restaurar la instantánea previa.
La IA, MCP y la UI solo emiten comandos; nunca mutan el timeline directamente.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from typing import Any

from aidivid.core.captions import CaptionError, parse_captions
from aidivid.core.effects import EffectError, parse_effect, shift_effects
from aidivid.core.timeline import (
    MAX_SPEED,
    MIN_SPEED,
    Caption,
    Clip,
    EditError,
    Marker,
    Timeline,
    Track,
    TrackKind,
    with_clips,
)

Handler = Callable[[Timeline, Mapping[str, Any]], Timeline]


def _int(args: Mapping[str, Any], key: str) -> int:
    value = args.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise EditError(f"el argumento {key!r} debe ser un entero")
    return value


def _str(args: Mapping[str, Any], key: str) -> str:
    value = args.get(key)
    if not isinstance(value, str) or not value:
        raise EditError(f"el argumento {key!r} debe ser un texto no vacío")
    return value


def _fresh(timeline: Timeline, args: Mapping[str, Any], key: str = "id") -> str:
    new_id = _str(args, key)
    if new_id in timeline.all_ids():
        raise EditError(f"el identificador {new_id!r} ya existe")
    return new_id


def _add_track(tl: Timeline, a: Mapping[str, Any]) -> Timeline:
    kind = _str(a, "kind")
    if kind not in ("video", "audio"):
        raise EditError("kind debe ser 'video' o 'audio'")
    track_kind: TrackKind = "video" if kind == "video" else "audio"
    return tl.with_track(Track(id=_fresh(tl, a), kind=track_kind))


def _insert_clip(tl: Timeline, a: Mapping[str, Any]) -> Timeline:
    track = tl.track(_str(a, "track_id"))
    clip = Clip(
        id=_fresh(tl, a),
        media_id=_str(a, "media_id"),
        start=_int(a, "start"),
        source_in=_int(a, "source_in"),
        duration=_int(a, "duration"),
        speed=_number_arg(a, "speed", MIN_SPEED, MAX_SPEED) if "speed" in a else 1.0,
    )
    return tl.replace_track(with_clips(track, (*track.clips, clip)))


def _split(tl: Timeline, a: Mapping[str, Any]) -> Timeline:
    track, clip = tl.find_clip(_str(a, "clip_id"))
    at = _int(a, "at")
    if not clip.start < at < clip.end:
        raise EditError("el punto de corte debe estar dentro del clip")
    offset = at - clip.start
    left = replace(
        clip, duration=offset, effects=tuple(e for e in clip.effects if e.type != "fade_out")
    )
    right = Clip(
        id=_fresh(tl, a, "new_id"),
        media_id=clip.media_id,
        start=at,
        source_in=clip.source_in + round(offset * clip.speed),
        duration=clip.end - at,
        effects=shift_effects(
            tuple(e for e in clip.effects if e.type not in ("fade_in", "crossfade")), offset
        ),
        gain_db=clip.gain_db,
        speed=clip.speed,
    )
    others = tuple(c for c in track.clips if c.id != clip.id)
    return tl.replace_track(with_clips(track, (*others, left, right)))


def _move(tl: Timeline, a: Mapping[str, Any]) -> Timeline:
    src_track, clip = tl.find_clip(_str(a, "clip_id"))
    dest_id = a.get("track_id", src_track.id)
    dest = tl.track(dest_id if isinstance(dest_id, str) else src_track.id)
    if dest.kind != src_track.kind:
        raise EditError("no se puede mover un clip a una pista de otro tipo")
    moved = replace(clip, start=_int(a, "start"))
    if dest.id == src_track.id:
        clips = tuple(c for c in dest.clips if c.id != clip.id)
        return tl.replace_track(with_clips(dest, (*clips, moved)))
    removed = replace(src_track, clips=tuple(c for c in src_track.clips if c.id != clip.id))
    return tl.replace_track(removed).replace_track(with_clips(dest, (*dest.clips, moved)))


def _trim(tl: Timeline, a: Mapping[str, Any]) -> Timeline:
    track, clip = tl.find_clip(_str(a, "clip_id"))
    edge, delta = _str(a, "edge"), _int(a, "delta")
    if edge == "start":
        new = replace(
            clip, start=clip.start + delta, source_in=clip.source_in + round(delta * clip.speed),
            duration=clip.duration - delta, effects=shift_effects(clip.effects, delta),
        )  # fmt: skip
    elif edge == "end":
        new = replace(clip, duration=clip.duration + delta)
    else:
        raise EditError("edge debe ser 'start' o 'end'")
    others = tuple(c for c in track.clips if c.id != clip.id)
    return tl.replace_track(with_clips(track, (*others, new)))


def _slip(tl: Timeline, a: Mapping[str, Any]) -> Timeline:
    track, clip = tl.find_clip(_str(a, "clip_id"))
    new = replace(clip, source_in=clip.source_in + _int(a, "delta"))
    others = tuple(c for c in track.clips if c.id != clip.id)
    return tl.replace_track(with_clips(track, (*others, new)))


def _roll(tl: Timeline, a: Mapping[str, Any]) -> Timeline:
    """Mueve el corte entre dos clips contiguos sin cambiar la duración total."""
    track, left = tl.find_clip(_str(a, "clip_id"))
    delta = _int(a, "delta")
    right = next((c for c in track.clips if c.start == left.end), None)
    if right is None:
        raise EditError("el clip no tiene un vecino contiguo a su derecha")
    new_left = replace(left, duration=left.duration + delta)
    new_right = replace(
        right, start=right.start + delta, source_in=right.source_in + round(delta * right.speed),
        duration=right.duration - delta, effects=shift_effects(right.effects, delta),
    )  # fmt: skip
    others = tuple(c for c in track.clips if c.id not in (left.id, right.id))
    return tl.replace_track(with_clips(track, (*others, new_left, new_right)))


MAX_RAMP_STEPS = 16


def _speed_ramp(tl: Timeline, a: Mapping[str, Any]) -> Timeline:
    """Rampa de velocidad: trocea el clip en escalones cuya velocidad cambia de `from` a `to`.

    Cada escalón es un clip normal (con su `speed`): audio y exportación van sincronizados;
    los clips posteriores de la pista se desplazan lo que cambie la duración total.
    """
    track, clip = tl.find_clip(_str(a, "clip_id"))
    start = _number_arg(a, "from_speed", MIN_SPEED, MAX_SPEED)
    end = _number_arg(a, "to_speed", MIN_SPEED, MAX_SPEED)
    steps = int(_number_arg(a, "steps", 2, MAX_RAMP_STEPS)) if "steps" in a else 8
    total = clip.source_span
    if total < steps:
        raise EditError("el clip es demasiado corto para tantos escalones")
    taken = tl.all_ids()
    parts: list[Clip] = []
    cursor, consumed = clip.start, 0
    for i in range(steps):
        span = total // steps if i < steps - 1 else total - consumed
        speed = round(start + (end - start) * (i + 0.5) / steps, 4)
        new_id = f"{clip.id}-r{i + 1}"
        while new_id in taken:
            new_id += "x"
        taken.add(new_id)
        dropped = {"fade_in", "crossfade"} if i else set()
        if i < steps - 1:
            dropped |= {"fade_out"}
        effects = tuple(e for e in clip.effects if e.type not in dropped)
        parts.append(
            replace(
                clip,
                id=new_id,
                start=cursor,
                source_in=clip.source_in + consumed,
                duration=max(1, round(span / speed)),
                speed=speed,
                effects=shift_effects(effects, cursor - clip.start) if i else effects,
            )
        )
        cursor += parts[-1].duration
        consumed += span
    delta = cursor - clip.end
    rest = tuple(
        replace(c, start=c.start + delta) if c.start >= clip.end else c
        for c in track.clips
        if c.id != clip.id
    )
    return tl.replace_track(with_clips(track, (*rest, *parts)))


def _delete(tl: Timeline, a: Mapping[str, Any]) -> Timeline:
    track, clip = tl.find_clip(_str(a, "clip_id"))
    ripple = a.get("ripple", False)
    if not isinstance(ripple, bool):
        raise EditError("ripple debe ser booleano")
    remaining = []
    for c in track.clips:
        if c.id == clip.id:
            continue
        remaining.append(
            replace(c, start=c.start - clip.duration) if ripple and c.start >= clip.end else c
        )
    return tl.replace_track(with_clips(track, tuple(remaining)))


def _duplicate(tl: Timeline, a: Mapping[str, Any]) -> Timeline:
    track, clip = tl.find_clip(_str(a, "clip_id"))
    copy = replace(clip, id=_fresh(tl, a, "new_id"), start=clip.end)
    return tl.replace_track(with_clips(track, (*track.clips, copy)))


def _add_marker(tl: Timeline, a: Mapping[str, Any]) -> Timeline:
    frame = _int(a, "frame")
    if frame < 0:
        raise EditError("el marcador no puede estar antes del inicio")
    label = a.get("label", "")
    if not isinstance(label, str):
        raise EditError("label debe ser texto")
    return replace(tl, markers=(*tl.markers, Marker(_fresh(tl, a), frame, label)))


def _set_effects(tl: Timeline, a: Mapping[str, Any]) -> Timeline:
    track, clip = tl.find_clip(_str(a, "clip_id"))
    raw = a.get("effects")
    if not isinstance(raw, list) or len(raw) > 20:
        raise EditError("effects debe ser una lista de hasta 20 efectos")
    try:
        effects = tuple(parse_effect(e) for e in raw)
    except EffectError as exc:
        raise EditError(str(exc)) from exc
    others = tuple(c for c in track.clips if c.id != clip.id)
    return tl.replace_track(with_clips(track, (*others, replace(clip, effects=effects))))


def _number_arg(a: Mapping[str, Any], key: str, low: float, high: float) -> float:
    value = a.get(key)
    if isinstance(value, bool) or not isinstance(value, int | float) or not low <= value <= high:
        raise EditError(f"{key!r} debe ser un número entre {low} y {high}")
    return float(value)


def _set_speed(tl: Timeline, a: Mapping[str, Any]) -> Timeline:
    """Cambia la velocidad conservando el tramo del medio: la duración en la línea se reajusta."""
    track, clip = tl.find_clip(_str(a, "clip_id"))
    speed = _number_arg(a, "speed", MIN_SPEED, MAX_SPEED)
    new = replace(clip, speed=speed, duration=max(1, round(clip.source_span / speed)))
    others = tuple(c for c in track.clips if c.id != clip.id)
    return tl.replace_track(with_clips(track, (*others, new)))


def _set_gain(tl: Timeline, a: Mapping[str, Any]) -> Timeline:
    track, clip = tl.find_clip(_str(a, "clip_id"))
    gain = _number_arg(a, "gain_db", -60.0, 24.0)
    others = tuple(c for c in track.clips if c.id != clip.id)
    return tl.replace_track(with_clips(track, (*others, replace(clip, gain_db=gain))))


def _set_track_audio(tl: Timeline, a: Mapping[str, Any]) -> Timeline:
    track = tl.track(_str(a, "track_id"))
    if set(a) - {"track_id", "volume_db", "muted", "duck_under"}:
        raise EditError("argumentos desconocidos en set_track_audio")
    new = track
    if "volume_db" in a:
        new = replace(new, volume_db=_number_arg(a, "volume_db", -60.0, 24.0))
    if "muted" in a:
        if not isinstance(a["muted"], bool):
            raise EditError("muted debe ser booleano")
        new = replace(new, muted=a["muted"])
    if "duck_under" in a:
        key = a["duck_under"]
        if key is not None:
            key_track = tl.track(key if isinstance(key, str) else "")
            if key_track.id == track.id or key_track.kind != "audio" or track.kind != "audio":
                raise EditError("duck_under debe ser otra pista de audio")
            if key_track.duck_under == track.id:
                raise EditError("las pistas no pueden atenuarse entre sí")
        new = replace(new, duck_under=key)
    return tl.replace_track(new)


def _add_caption(tl: Timeline, a: Mapping[str, Any]) -> Timeline:
    text = a.get("text")
    if not isinstance(text, str) or not text.strip() or len(text) > 500:
        raise EditError("text debe ser un texto de 1 a 500 caracteres")
    style = a.get("style", "subtitle")
    if style not in ("subtitle", "title", "lower_third"):
        raise EditError("style debe ser subtitle, title o lower_third")
    caption = Caption(_fresh(tl, a), _int(a, "start"), _int(a, "duration"), text, str(style))
    if caption.start < 0 or caption.duration < 1:
        raise EditError("inicio o duración de subtítulo inválidos")
    return replace(tl, captions=(*tl.captions, caption))


def _remove_caption(tl: Timeline, a: Mapping[str, Any]) -> Timeline:
    cid = _str(a, "caption_id")
    if all(c.id != cid for c in tl.captions):
        raise EditError(f"el subtítulo {cid!r} no existe")
    return replace(tl, captions=tuple(c for c in tl.captions if c.id != cid))


def _import_captions(tl: Timeline, a: Mapping[str, Any]) -> Timeline:
    text, prefix = a.get("text"), _str(a, "prefix")
    if not isinstance(text, str) or len(text) > 2_000_000:
        raise EditError("text debe ser el contenido del archivo SRT/VTT")
    try:
        raws = parse_captions(text, tl.fps)
    except CaptionError as exc:
        raise EditError(str(exc)) from exc
    existing = tl.all_ids()
    items = []
    for n, raw in enumerate(raws, 1):
        cid = f"{prefix}-{n}"
        if cid in existing:
            raise EditError(f"el identificador {cid!r} ya existe")
        items.append(Caption(cid, raw.start, raw.duration, raw.text, "subtitle"))
    return replace(tl, captions=(*tl.captions, *items))


HANDLERS: Mapping[str, Handler] = {
    "set_clip_effects": _set_effects,
    "set_clip_gain": _set_gain,
    "set_clip_speed": _set_speed,
    "speed_ramp": _speed_ramp,
    "set_track_audio": _set_track_audio,
    "add_caption": _add_caption,
    "remove_caption": _remove_caption,
    "import_captions": _import_captions,
    "add_track": _add_track,
    "insert_clip": _insert_clip,
    "split_clip": _split,
    "move_clip": _move,
    "trim_clip": _trim,
    "slip_clip": _slip,
    "roll_edit": _roll,
    "delete_clip": _delete,
    "duplicate_clip": _duplicate,
    "add_marker": _add_marker,
}


@dataclass(frozen=True)
class Command:
    """Orden de edición descrita por datos: `op` + argumentos."""

    op: str
    args: Mapping[str, Any] = field(default_factory=dict)

    def apply(self, timeline: Timeline) -> Timeline:
        handler = HANDLERS.get(self.op)
        if handler is None:
            raise EditError(f"operación desconocida: {self.op!r}")
        return handler(timeline, self.args)

    def to_dict(self) -> dict[str, Any]:
        return {"op": self.op, "args": dict(self.args)}


def command_from_dict(data: Mapping[str, Any]) -> Command:
    if set(data) - {"op", "args"} or not isinstance(data.get("op"), str):
        raise EditError("un comando necesita 'op' y 'args'")
    args = data.get("args", {})
    if not isinstance(args, dict):
        raise EditError("'args' debe ser un objeto")
    if data["op"] not in HANDLERS:
        raise EditError(f"operación desconocida: {data['op']!r}")
    return Command(data["op"], args)


@dataclass
class CommandStack:
    """Estado actual con historial de deshacer/rehacer."""

    timeline: Timeline = field(default_factory=Timeline)
    _undo: list[Timeline] = field(default_factory=list)
    _redo: list[Timeline] = field(default_factory=list)

    @property
    def can_undo(self) -> bool:
        return bool(self._undo)

    @property
    def can_redo(self) -> bool:
        return bool(self._redo)

    def execute(self, command: Command) -> Timeline:
        """Aplica el comando; si falla, el estado queda intacto."""
        new_state = command.apply(self.timeline)
        self._undo.append(self.timeline)
        self._redo.clear()
        self.timeline = new_state
        return new_state

    def undo(self) -> Timeline:
        if not self._undo:
            raise EditError("no hay nada que deshacer")
        self._redo.append(self.timeline)
        self.timeline = self._undo.pop()
        return self.timeline

    def redo(self) -> Timeline:
        if not self._redo:
            raise EditError("no hay nada que rehacer")
        self._undo.append(self.timeline)
        self.timeline = self._redo.pop()
        return self.timeline

    def execute_transaction(self, commands: list[Command]) -> Timeline:
        """Aplica varios comandos como un solo paso deshacible (todo o nada)."""
        state = self.timeline
        for command in commands:
            state = command.apply(state)
        self._undo.append(self.timeline)
        self._redo.clear()
        self.timeline = state
        return state
