"""Planificador de ediciones de varios pasos (F-16+).

El LLM solo elige herramientas de una lista cerrada (`copilot.PLAN_TOOLS`); aquí cada llamada se
convierte en un PASO revisable calculado sobre el estado que dejó el paso anterior. Todos los
pasos de edición se aplican juntos como UNA transacción (un solo Deshacer). Los pasos que generan
archivos (stems, voz, quitar fondo) son OFERTAS: nunca se ejecutan desde aquí.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path

from aidivid.ai.copilot import (
    PLAN_TOOLS,
    CopilotError,
    ParsedCall,
    build_prompt,
    clean_language,
    parse_plan_calls,
    request_mentions,
)
from aidivid.ai.proposals import Proposal, ProposalError, digest
from aidivid.ai.providers import LLM, AIUnavailableError, Segment, Word
from aidivid.ai.reframe import Detection, reframe_command, smooth_path, to_keyframes
from aidivid.ai.silence import Interval, cut_commands, filler_intervals, to_frames
from aidivid.core.commands import Command, CommandStack
from aidivid.core.effects import effect_to_dict
from aidivid.core.errors import AIDividError
from aidivid.core.project import MediaRef
from aidivid.core.timeline import Clip, Timeline

MAX_STEP_COMMANDS = 400
MAX_CAPTIONS = 300
SHOT_SECONDS = 3.0
# Un paso elimina demasiado contenido: se avisa en el plan (el usuario siempre revisa).
BIG_CUT_FRACTION = 0.5
_CUT_TOOLS = frozenset({"remove_silences", "remove_fillers", "delete_clip", "split_clip"})


class PlanStepError(AIDividError):
    """Un paso no se pudo calcular; el plan lo omite y explica el motivo."""


@dataclass(frozen=True)
class Offer:
    """Acción que genera archivos: solo se ofrece, la UI la lanza tras confirmar."""

    action: str  # separate_voice | synthesize_speech | remove_background
    media_id: str | None = None
    text: str | None = None


@dataclass(frozen=True)
class PlanStep:
    tool: str
    title: str
    summary: str
    commands: tuple[Command, ...]
    duration_before: int
    duration_after: int
    offer: Offer | None = None


@dataclass(frozen=True)
class SkippedStep:
    tool: str
    reason: str


@dataclass(frozen=True)
class Plan:
    request: str
    base: str
    steps: tuple[PlanStep, ...]
    skipped: tuple[SkippedStep, ...]
    warnings: tuple[str, ...]
    duration_before: int
    duration_after: int
    id: str = field(default_factory=lambda: str(uuid.uuid4()))

    def proposal(self, through: int | None = None) -> Proposal:
        """Los primeros `through` pasos (todos si es `None`) como una sola propuesta."""
        chosen = self.steps if through is None else self.steps[:through]
        commands = tuple(c for s in chosen for c in s.commands)
        if not commands:
            raise ProposalError("los pasos elegidos no cambian la línea de tiempo")
        after = chosen[-1].duration_after if chosen else self.duration_before
        for step in reversed(chosen):
            if step.commands:
                after = step.duration_after
                break
        return Proposal(
            "plan", "Plan del copiloto", commands, self.base, self.duration_before, after, self.id
        )


@dataclass(frozen=True)
class PlanServices:
    """Capacidades que el planificador usa; el servidor las conecta, las pruebas las falsean."""

    media: Callable[[str], MediaRef]
    silences: Callable[[str, float, float, float | None], list[Interval]]
    segments: Callable[[str, str | None], list[Segment]] | None = None
    find: Callable[[str, str, int], list[tuple[float, float]]] | None = None
    library: Callable[[], Sequence[MediaRef]] | None = None  # medios del proyecto (B-roll)
    track: Callable[[str], list[Detection]] | None = None  # rostro principal por tiempo
    offers: frozenset[str] = frozenset()  # acciones disponibles: separate_voice, ...


def _siblings(timeline: Timeline, clip_id: str) -> list[Clip]:
    """Trozos del mismo medio en la misma pista (tras cortes el id original es solo uno)."""
    track, clip = timeline.find_clip(clip_id)
    same = [c for c in track.clips if c.media_id == clip.media_id]
    return sorted(same, key=lambda c: c.start, reverse=True)  # de atrás hacia delante


def _words(segments: list[Segment]) -> list[Word]:
    return [w for s in segments for w in s.words]


def _need_segments(svc: PlanServices) -> Callable[[str, str | None], list[Segment]]:
    if svc.segments is None:
        raise PlanStepError("no hay modelo de transcripción instalado")
    return svc.segments


def _lang(args: Mapping[str, object]) -> str | None:
    return clean_language(args.get("language"))


def _cut_step(
    timeline: Timeline, clip_id: str, intervals: list[Interval], keep_s: float, tag: str
) -> list[Command]:
    commands: list[Command] = []
    for n, clip in enumerate(_siblings(timeline, clip_id)):
        commands += cut_commands(timeline, clip.id, intervals, keep_s=keep_s, prefix=f"{tag}{n}")
    if not commands:
        raise PlanStepError("no hay nada que quitar")
    return commands


def _remove_silences(tl: Timeline, a: Mapping[str, object], svc: PlanServices, tag: str) -> tuple:  # type: ignore[type-arg]
    clip = tl.find_clip(str(a["clip_id"]))[1]
    ref = svc.media(clip.media_id)
    found = svc.silences(
        ref.path,
        float(a.get("threshold_db", -35.0)),  # type: ignore[arg-type]
        float(a.get("min_silence_s", 0.5)),  # type: ignore[arg-type]
        ref.duration_s,
    )
    commands = _cut_step(tl, clip.id, found, 0.15, tag)
    return commands, f"{len(found)} silencio(s) detectado(s)"


def _remove_fillers(tl: Timeline, a: Mapping[str, object], svc: PlanServices, tag: str) -> tuple:  # type: ignore[type-arg]
    clip = tl.find_clip(str(a["clip_id"]))[1]
    segments = _need_segments(svc)(clip.media_id, _lang(a))
    found = filler_intervals(_words(segments))
    if not found:
        raise PlanStepError("no se encontraron muletillas")
    return _cut_step(tl, clip.id, found, 0.0, tag), f"{len(found)} muletilla(s)"


def _captions(tl: Timeline, a: Mapping[str, object], svc: PlanServices, tag: str) -> tuple:  # type: ignore[type-arg]
    clip = tl.find_clip(str(a["clip_id"]))[1]
    segments = _need_segments(svc)(clip.media_id, _lang(a))
    commands: list[Command] = []
    for piece in sorted(_siblings(tl, clip.id), key=lambda c: c.start):
        for seg in segments:
            start = piece.start + to_frames(seg.start, tl.fps) - piece.source_in
            end = piece.start + to_frames(seg.end, tl.fps) - piece.source_in
            start, end = max(start, piece.start), min(end, piece.end)
            text = seg.text.strip()[:500]
            if end - start >= 1 and text and len(commands) < MAX_CAPTIONS:
                commands.append(
                    Command(
                        "add_caption",
                        {
                            "id": f"{tag}-c{len(commands)}",
                            "text": text,
                            "start": start,
                            "duration": end - start,
                            "style": "subtitle",
                        },
                    )
                )
    if not commands:
        raise PlanStepError("la transcripción no tiene texto en este clip")
    return commands, f"{len(commands)} subtítulo(s)"


def _reframe(tl: Timeline, a: Mapping[str, object], svc: PlanServices, tag: str) -> tuple:  # type: ignore[type-arg]
    del tag
    clips = _siblings(tl, str(a["clip_id"]))
    follow = "center_x" not in a and svc.track is not None
    path: list[Detection] = []
    if follow and svc.track is not None:
        path = smooth_path(svc.track(clips[0].media_id))
    center = float(a.get("center_x", 0.5))  # type: ignore[arg-type]
    commands = []
    followed = 0
    for clip in clips:
        existing = [effect_to_dict(e) for e in clip.effects]
        keys = to_keyframes(path, tl.fps, clip.source_in, clip.duration, clip.speed) if path else []
        followed += bool(keys)
        keys = keys or [{"frame": 0, "value": center}]
        commands.append(reframe_command(clip.id, keys, (9, 16), existing))
    if followed:
        return commands, f"recorte vertical 9:16 siguiendo el rostro ({len(path)} detecciones)"
    if follow:
        return commands, "recorte vertical 9:16 centrado (no se detectó ningún rostro)"
    return commands, "recorte vertical 9:16 fijo (sin seguimiento de sujeto)"


def _shots(tl: Timeline, a: Mapping[str, object], svc: PlanServices, tag: str) -> tuple:  # type: ignore[type-arg]
    if svc.find is None:
        raise PlanStepError("no hay modelo de búsqueda visual instalado")
    media_id, query = str(a["media_id"]), str(a["query"])
    ref = svc.media(media_id)
    hits = svc.find(media_id, query, int(a.get("k", 5)))  # type: ignore[call-overload]
    if not hits:
        raise PlanStepError("no se encontraron planos")
    on_timeline = [c for t in tl.tracks for c in t.clips if c.media_id == media_id]
    commands: list[Command] = []
    if on_timeline:
        for n, (sec, _score) in enumerate(hits):
            frame_in_media = to_frames(sec, tl.fps)
            for c in on_timeline:
                if c.source_in <= frame_in_media < c.source_in + c.duration:
                    at = c.start + frame_in_media - c.source_in
                    commands.append(
                        Command(
                            "add_marker", {"id": f"{tag}-m{n}", "frame": at, "label": query[:60]}
                        )
                    )
                    break
        summary = f"{len(commands)} marcador(es) en los planos que coinciden"
    else:
        if ref.kind != "video":
            raise PlanStepError("solo se pueden insertar planos de un vídeo")
        track = next((t for t in tl.tracks if t.kind == "video"), None)
        track_id = track.id if track else f"{tag}-v"
        if track is None:
            commands.append(Command("add_track", {"id": track_id, "kind": "video"}))
        cursor = max((c.end for c in track.clips), default=0) if track else 0
        total = to_frames(ref.duration_s or 0.0, tl.fps)
        length = to_frames(SHOT_SECONDS, tl.fps)
        for n, (sec, _score) in enumerate(sorted(hits)):
            source_in = max(0, to_frames(sec, tl.fps) - length // 3)
            duration = min(length, total - source_in) if total else length
            if duration < 1:
                continue
            commands.append(
                Command(
                    "insert_clip",
                    {
                        "id": f"{tag}-s{n}",
                        "track_id": track_id,
                        "media_id": media_id,
                        "start": cursor,
                        "source_in": source_in,
                        "duration": duration,
                    },
                )
            )
            cursor += duration
        summary = f"{len(commands)} plano(s) insertado(s) al final"
    if not commands:
        raise PlanStepError("ningún plano cae dentro de lo que hay en la línea de tiempo")
    return commands, summary


BROLL_MIN_SCORE = 0.18  # similitud CLIP mínima para proponer una toma de apoyo
BROLL_MAX = 6
BROLL_MIN_SEGMENT_S = 1.5


def _broll(tl: Timeline, a: Mapping[str, object], svc: PlanServices, tag: str) -> tuple:  # type: ignore[type-arg]
    """B-roll (F-22): por cada frase de un clip busca en la biblioteca una toma que la ilustre."""
    if svc.find is None or svc.library is None:
        raise PlanStepError("no hay modelo de búsqueda visual instalado")
    clip = tl.find_clip(str(a["clip_id"]))[1]
    segments = _need_segments(svc)(clip.media_id, _lang(a))
    library = [m for m in svc.library() if m.kind == "video" and m.id != clip.media_id]
    if not library:
        raise PlanStepError("la biblioteca no tiene otros videos para usar como B-roll")
    length = to_frames(SHOT_SECONDS, tl.fps)
    found: list[tuple[float, int, int, MediaRef, int]] = []  # puntuación, inicio, duración, ...
    for seg in segments:
        text = seg.text.strip()
        start = clip.start + to_frames(seg.start, tl.fps) - clip.source_in
        end = min(clip.end, clip.start + to_frames(seg.end, tl.fps) - clip.source_in)
        start = max(start, clip.start)
        if not text or seg.end - seg.start < BROLL_MIN_SEGMENT_S or end - start < 1:
            continue
        best: tuple[float, MediaRef, float] | None = None
        for ref in library:
            hits = svc.find(ref.id, text, 1)
            if hits and (best is None or hits[0][1] > best[0]):
                best = (hits[0][1], ref, hits[0][0])
        if best is None or best[0] < BROLL_MIN_SCORE:
            continue
        score, ref, second = best
        source_in = max(0, to_frames(second, tl.fps) - length // 3)
        total = to_frames(ref.duration_s or 0.0, tl.fps)
        duration = min(length, end - start, (total - source_in) if total else length)
        if duration >= 1:
            found.append((score, start, duration, ref, source_in))
    if not found:
        raise PlanStepError("ninguna toma de la biblioteca ilustra lo que se dice en este clip")
    chosen = sorted(sorted(found, key=lambda f: -f[0])[:BROLL_MAX], key=lambda f: f[1])
    track_id = f"{tag}-broll"
    commands = [
        Command("add_track", {"id": track_id, "kind": "video"}),
        Command("set_track_audio", {"track_id": track_id, "muted": True}),
    ]
    for n, (_score, start, duration, ref, source_in) in enumerate(chosen):
        commands.append(
            Command(
                "insert_clip",
                {
                    "id": f"{tag}-b{n}",
                    "track_id": track_id,
                    "media_id": ref.id,
                    "start": start,
                    "source_in": source_in,
                    "duration": duration,
                },
            )
        )
    return commands, f"{len(chosen)} toma(s) de apoyo sobre el clip, en una pista nueva y sin audio"


_BUILDERS: Mapping[str, Callable[..., tuple]] = {  # type: ignore[type-arg]
    "remove_silences": _remove_silences,
    "remove_fillers": _remove_fillers,
    "generate_captions": _captions,
    "reframe_vertical": _reframe,
    "find_shots": _shots,
    "suggest_broll": _broll,
}
_TITLES = {
    "remove_silences": "Quitar silencios",
    "remove_fillers": "Quitar muletillas",
    "generate_captions": "Generar subtítulos",
    "reframe_vertical": "Recorte vertical",
    "find_shots": "Buscar planos",
    "suggest_broll": "Proponer B-roll",
    "separate_voice": "Separar voz y resto",
    "synthesize_speech": "Generar locución",
    "remove_background": "Quitar fondo",
    "split_clip": "Dividir clip",
    "delete_clip": "Eliminar clip",
    "add_marker": "Añadir marcador",
    "add_caption": "Añadir subtítulo",
    "set_clip_gain": "Cambiar volumen",
}
_OFFER_ACTIONS = {"separate_voice", "synthesize_speech", "remove_background"}
_ORDER = {"remove_silences": 0, "remove_fillers": 0, "generate_captions": 2}


def _offer_step(call: ParsedCall, tl: Timeline, svc: PlanServices) -> PlanStep:
    if call.tool not in svc.offers:
        raise PlanStepError("la herramienta local no está instalada")
    media_id = call.args.get("media_id")
    if isinstance(media_id, str):
        ref = svc.media(media_id)
        if call.tool == "remove_background" and ref.kind != "image":
            raise PlanStepError("quitar fondo solo funciona con imágenes")
        if call.tool == "separate_voice" and ref.kind == "image":
            raise PlanStepError("una imagen no tiene voz")
    text = call.args.get("text")
    offer = Offer(call.tool, media_id if isinstance(media_id, str) else None,
                  text if isinstance(text, str) else None)  # fmt: skip
    return PlanStep(
        call.tool, _TITLES[call.tool], "Genera archivos nuevos: se pedirá confirmación aparte",
        (), tl.duration, tl.duration, offer,
    )  # fmt: skip


def _resolve_clip_id(tl: Timeline, call: ParsedCall) -> ParsedCall:
    """El modelo a veces manda el id del MEDIO o uno inventado: se reubica el clip real.

    Solo se corrige cuando no hay ambigüedad (un clip de ese medio, o un único clip en total).
    """
    raw = call.args.get("clip_id")
    clips = [c for t in tl.tracks for c in t.clips]
    if not isinstance(raw, str) or any(c.id == raw for c in clips):
        return call
    by_media = [c for c in clips if c.media_id == raw]
    pick = by_media[0] if by_media else (clips[0] if len({c.id for c in clips}) == 1 else None)
    if pick is None:
        return call
    return replace(call, args={**call.args, "clip_id": pick.id})


_NEEDS_NORMAL_SPEED = frozenset(
    {"remove_silences", "remove_fillers", "generate_captions", "suggest_broll"}
)


def _edit_step(call: ParsedCall, tl: Timeline, svc: PlanServices) -> tuple[PlanStep, Timeline]:
    call = _resolve_clip_id(tl, call)
    if call.tool in _NEEDS_NORMAL_SPEED:
        clip_id = call.args.get("clip_id")
        if isinstance(clip_id, str) and any(
            c.speed != 1.0 for t in tl.tracks for c in t.clips if c.id == clip_id
        ):
            raise PlanStepError("el clip tiene otra velocidad: vuelve a 1 para esta herramienta")
    tag = f"cp{uuid.uuid4().hex[:6]}"
    if call.tool in _BUILDERS:
        commands, summary = _BUILDERS[call.tool](tl, call.args, svc, tag)
    else:  # herramientas básicas del copiloto
        from aidivid.ai.copilot import TOOLS, _fresh_ids  # noqa: PLC0415

        commands = [Command(TOOLS[call.tool].op, {**call.args, **_fresh_ids(call.tool)})]
        summary = "Cambio directo pedido por el usuario"
    if len(commands) > MAX_STEP_COMMANDS:
        raise PlanStepError("el paso es demasiado grande")
    try:
        after = CommandStack(tl).execute_transaction(list(commands))
    except AIDividError as exc:
        raise PlanStepError(str(exc)) from exc
    delta = (tl.duration - after.duration) / tl.fps[0] * tl.fps[1]
    if delta:
        summary += f" · {'-' if delta > 0 else '+'}{abs(delta):.1f} s"
    step = PlanStep(call.tool, _TITLES.get(call.tool, call.tool), summary, tuple(commands),
                    tl.duration, after.duration)  # fmt: skip
    return step, after


# Herramientas por clip: si el modelo eligió un clip sin nada que hacer, se prueban los demás
# (p. ej. «quita silencios» con varios clips: el silencio puede estar en otro).
_TRY_OTHER_CLIPS = frozenset({"remove_silences", "remove_fillers"})


def _on_other_clips(
    call: ParsedCall, tl: Timeline, svc: PlanServices
) -> list[tuple[PlanStep, Timeline]]:
    done: list[tuple[PlanStep, Timeline]] = []
    current = tl
    first = call.args.get("clip_id")
    for clip in [c for t in tl.tracks if t.kind == "video" for c in t.clips if c.id != first]:
        try:
            alt = replace(call, args={**call.args, "clip_id": clip.id})
            step, current = _edit_step(alt, current, svc)
        except (PlanStepError, AIUnavailableError):
            continue
        done.append((step, current))
    return done


def build_plan(
    request: str, calls: list[ParsedCall], timeline: Timeline, svc: PlanServices
) -> Plan:
    """Convierte llamadas validadas en pasos calculados en cadena; omite los fallidos."""
    ordered = sorted(
        enumerate(calls),
        key=lambda ic: (ic[1].tool in _OFFER_ACTIONS, _ORDER.get(ic[1].tool, 1), ic[0]),
    )
    current = timeline
    steps: list[PlanStep] = []
    skipped: list[SkippedStep] = []
    for _, call in ordered:
        try:
            if not request_mentions(request, call.tool):
                raise PlanStepError("tu petición no pide esta acción (posible texto inyectado)")
            if call.tool in _OFFER_ACTIONS:
                steps.append(_offer_step(call, current, svc))
            else:
                try:
                    step, current = _edit_step(call, current, svc)
                    steps.append(step)
                except PlanStepError:
                    if call.tool not in _TRY_OTHER_CLIPS:
                        raise
                    found = _on_other_clips(call, current, svc)
                    if not found:
                        raise
                    steps.extend(st for st, _ in found)
                    current = found[-1][1]
        except (AIDividError, AIUnavailableError) as exc:
            skipped.append(SkippedStep(call.tool, str(exc)))
    if not steps:
        reasons = "; ".join(f"{s.tool}: {s.reason}" for s in skipped)
        raise CopilotError(f"ningún paso es aplicable ({reasons})")
    warnings: list[str] = []
    if timeline.duration and current.duration < timeline.duration * (1 - BIG_CUT_FRACTION):
        pct = round(100 * (1 - current.duration / timeline.duration))
        warnings.append(f"El plan elimina el {pct} % de la duración. Revísalo antes de aplicar.")
    return Plan(request, digest(timeline), tuple(steps), tuple(skipped), tuple(warnings),
                timeline.duration, current.duration)  # fmt: skip


def plan_edit(llm: LLM, timeline: Timeline, request: str, data: str, svc: PlanServices) -> Plan:
    system, user = build_prompt(request, data, PLAN_TOOLS)
    calls = parse_plan_calls(llm.complete(system, user))
    return build_plan(request, calls, timeline, svc)


def media_context(timeline_dict: Mapping[str, object], media: Sequence[MediaRef]) -> str:
    """Datos del proyecto para el bloque `<datos>` (los nombres de archivo son no fiables)."""
    items = [
        {"id": m.id, "name": Path(m.path).name, "kind": m.kind, "duration_s": m.duration_s}
        for m in media
    ]
    return json.dumps({"timeline": timeline_dict, "media": items}, ensure_ascii=False)
