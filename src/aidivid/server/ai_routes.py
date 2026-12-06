"""Rutas de IA local: propuestas revisables (F-13…F-16). Sin modelo instalado devuelven 503."""

from __future__ import annotations

import json
from collections import OrderedDict
from pathlib import Path

from fastapi import FastAPI

from aidivid.ai.copilot import plan_with_llm
from aidivid.ai.device import detect_device
from aidivid.ai.editing import (
    EditingError,
    first_cut,
    order_media_with_llm,
    transcript_cuts,
)
from aidivid.ai.planner import Plan, PlanServices, media_context, plan_edit
from aidivid.ai.proposals import Proposal, make_proposal
from aidivid.ai.providers import (
    LLM,
    AIUnavailableError,
    Segment,
    Transcriber,
    to_srt,
    to_vtt,
)
from aidivid.ai.reframe import Detection
from aidivid.ai.silence import SilenceError, cut_commands, detect_silences, filler_intervals
from aidivid.ai.toolbox import AITools
from aidivid.audio.sync import SyncError, decode_mono, estimate_offset
from aidivid.core.commands import Command
from aidivid.core.errors import AIDividError
from aidivid.core.timeline import timeline_to_dict
from aidivid.interchange.edl import parse_edl, reel_name, timeline_to_edl
from aidivid.interchange.fcpxml import parse_fcpxml, timeline_to_fcpxml
from aidivid.interchange.imports import ImportedClip, build_commands
from aidivid.interchange.otio import timeline_to_otio
from aidivid.media.qc import check_timeline
from aidivid.media.tools import ToolMissingError, find_tool
from aidivid.server.models import (
    AIStatus,
    CommandIn,
    CopilotIn,
    FillerProposalIn,
    FirstCutIn,
    InterchangeImportIn,
    InterchangeOut,
    PlanApplyIn,
    PlanIn,
    PlanOfferOut,
    PlanOut,
    PlanStepOut,
    ProposalOut,
    QCIssueOut,
    QCReport,
    SegmentOut,
    SilenceProposalIn,
    SkippedStepOut,
    SyncProposalIn,
    TimelineOut,
    TranscribeIn,
    TranscriptEditIn,
    TranscriptOut,
    TranscriptWordOut,
    TranscriptWordsOut,
)
from aidivid.server.problems import ApiError
from aidivid.server.security import Authed
from aidivid.server.service import ProjectService

MAX_PROPOSALS = 20
MAX_TRANSCRIPTS = 8
MIN_SYNC_CONFIDENCE = 0.1


def _out(p: Proposal) -> ProposalOut:
    return ProposalOut(
        id=p.id,
        kind=p.kind,
        title=p.title,
        commands=[CommandIn(op=c.op, args=dict(c.args)) for c in p.commands],
        duration_before=p.duration_before,
        duration_after=p.duration_after,
        saved_frames=p.saved_frames,
    )


def _plan_out(p: Plan) -> PlanOut:
    return PlanOut(
        id=p.id,
        request=p.request,
        steps=[
            PlanStepOut(
                tool=s.tool,
                title=s.title,
                summary=s.summary,
                kind="offer" if s.offer else "edit",
                commands=[CommandIn(op=c.op, args=dict(c.args)) for c in s.commands],
                duration_before=s.duration_before,
                duration_after=s.duration_after,
                offer=PlanOfferOut(
                    action=s.offer.action,  # type: ignore[arg-type]
                    media_id=s.offer.media_id,
                    text=s.offer.text,
                )
                if s.offer
                else None,
            )
            for s in p.steps
        ],
        skipped=[SkippedStepOut(tool=k.tool, reason=k.reason) for k in p.skipped],
        warnings=list(p.warnings),
        duration_before=p.duration_before,
        duration_after=p.duration_after,
        saved_frames=p.duration_before - p.duration_after,
    )


def install_ai_routes(
    app: FastAPI,
    service: ProjectService,
    transcriber: Transcriber | None,
    llm: LLM | None,
    tools: AITools | None = None,
) -> None:
    extra = tools or AITools()
    proposals: OrderedDict[str, Proposal] = OrderedDict()

    def remember(p: Proposal) -> ProposalOut:
        proposals[p.id] = p
        while len(proposals) > MAX_PROPOSALS:
            proposals.popitem(last=False)
        return _out(p)

    def need_transcriber() -> Transcriber:
        if transcriber is None:
            raise ApiError(503, "Sin modelo de transcripción", "Instala el extra 'ai' y el modelo")
        return transcriber

    def propose(kind: str, title: str, commands: list) -> ProposalOut:  # type: ignore[type-arg]
        timeline = service.timeline()[0]
        try:
            return remember(make_proposal(kind, title, timeline, commands))
        except AIDividError as exc:
            raise ApiError(422, "Propuesta no válida", str(exc)) from exc

    @app.get("/v1/ai/status", operation_id="getAIStatus")
    def ai_status(_: Authed) -> AIStatus:
        device = detect_device()
        return AIStatus(
            transcriber=transcriber is not None,
            llm=llm is not None,
            device=device.kind,
            detail=device.detail,
            visual_search=extra.searcher is not None,
            stems=extra.stems is not None,
            background_removal=extra.matting is not None,
            face_tracking=extra.faces is not None,
            speech=extra.speech is not None,
        )

    @app.post("/v1/ai/transcriptions", operation_id="transcribeMedia")
    def transcribe(body: TranscribeIn, _: Authed) -> TranscriptOut:
        engine = need_transcriber()
        ref = service.media(body.media_id)
        try:
            segments = engine.transcribe(Path(ref.path), body.language)
        except AIUnavailableError as exc:
            raise ApiError(503, "IA no disponible", str(exc)) from exc
        return TranscriptOut(
            segments=[SegmentOut(text=s.text, start=s.start, end=s.end) for s in segments],
            srt=to_srt(segments),
            vtt=to_vtt(segments),
        )

    @app.post("/v1/ai/silence-proposals", operation_id="proposeSilenceCuts", status_code=201)
    def silence(body: SilenceProposalIn, _: Authed) -> ProposalOut:
        timeline = service.timeline()[0]
        try:
            clip = timeline.find_clip(body.clip_id)[1]
            ref = service.media(clip.media_id)
            found = detect_silences(
                find_tool("ffmpeg"), ref.path, body.threshold_db, body.min_silence_s, ref.duration_s
            )
            commands = cut_commands(timeline, clip.id, found, keep_s=body.keep_s)
        except ToolMissingError as exc:
            raise ApiError(503, "Falta ffmpeg", str(exc)) from exc
        except SilenceError as exc:
            raise ApiError(422, "No se pudo analizar", str(exc)) from exc
        except AIDividError as exc:
            raise ApiError(422, "Clip no válido", str(exc)) from exc
        return propose("silence", "Quitar silencios", commands)

    @app.post("/v1/ai/filler-proposals", operation_id="proposeFillerCuts", status_code=201)
    def fillers(body: FillerProposalIn, _: Authed) -> ProposalOut:
        engine = need_transcriber()
        timeline = service.timeline()[0]
        try:
            clip = timeline.find_clip(body.clip_id)[1]
            ref = service.media(clip.media_id)
            segments = engine.transcribe(Path(ref.path), body.language)
            words = [w for s in segments for w in s.words]
            commands = cut_commands(timeline, clip.id, filler_intervals(words), keep_s=0.0)
        except AIUnavailableError as exc:
            raise ApiError(503, "IA no disponible", str(exc)) from exc
        except AIDividError as exc:
            raise ApiError(422, "Clip no válido", str(exc)) from exc
        return propose("fillers", "Quitar muletillas", commands)

    @app.post("/v1/ai/copilot", operation_id="askCopilot", status_code=201)
    def copilot(body: CopilotIn, _: Authed) -> ProposalOut:
        if llm is None:
            raise ApiError(503, "Sin modelo de lenguaje", "Configura un LLM local")
        timeline = service.timeline()[0]
        context = json.dumps(timeline_to_dict(timeline), ensure_ascii=False)
        try:
            return remember(plan_with_llm(llm, timeline, body.request, context))
        except AIDividError as exc:
            raise ApiError(422, "El copiloto no produjo una propuesta válida", str(exc)) from exc

    transcripts: OrderedDict[tuple[str, str, str | None], list[Segment]] = OrderedDict()
    plans: OrderedDict[str, Plan] = OrderedDict()

    def segments_of(media_id: str, language: str | None) -> list[Segment]:
        """Transcribe (con caché pequeña por medio+idioma) para no repetir el trabajo."""
        engine = need_transcriber()
        ref = service.media(media_id)
        key = (ref.id, ref.fingerprint, language)
        if key not in transcripts:
            transcripts[key] = engine.transcribe(Path(ref.path), language)
            while len(transcripts) > MAX_TRANSCRIPTS:
                transcripts.popitem(last=False)
        return transcripts[key]

    def silences_of(
        path: str, threshold_db: float, min_s: float, duration: float | None
    ) -> list[tuple[float, float]]:
        try:
            return detect_silences(find_tool("ffmpeg"), path, threshold_db, min_s, duration)
        except ToolMissingError as exc:
            raise AIUnavailableError(str(exc)) from exc

    offers = frozenset(
        name
        for name, tool in (
            ("separate_voice", extra.stems),
            ("remove_background", extra.matting),
            ("synthesize_speech", extra.speech),
        )
        if tool is not None
    )

    def find_shots(media_id: str, query: str, k: int) -> list[tuple[float, float]]:
        if extra.searcher is None:
            raise AIUnavailableError("no hay modelo de búsqueda visual")
        return extra.searcher.find(Path(service.media(media_id).path), query, k, 2.0)

    def track_faces(media_id: str) -> list[Detection]:
        ref = service.media(media_id)
        if extra.faces is None or ref.width is None or ref.height is None:
            raise AIUnavailableError("no hay detector de rostros")
        return extra.faces.track(ref.path, ref.width, ref.height)

    @app.post("/v1/ai/plans", operation_id="planEdit", status_code=201)
    def plan(body: PlanIn, _: Authed) -> PlanOut:
        if llm is None:
            raise ApiError(503, "Sin modelo de lenguaje", "Configura un LLM local")
        timeline = service.timeline()[0]
        svc = PlanServices(
            media=service.media,
            silences=silences_of,
            segments=segments_of if transcriber is not None else None,
            find=find_shots if extra.searcher is not None else None,
            track=track_faces if extra.faces is not None else None,
            library=lambda: service.project().media,
            offers=offers,
        )
        data = media_context(timeline_to_dict(timeline), service.project().media)
        try:
            built = plan_edit(llm, timeline, body.request, data, svc)
        except AIUnavailableError as exc:
            raise ApiError(503, "IA no disponible", str(exc)) from exc
        except AIDividError as exc:
            raise ApiError(422, "El copiloto no produjo un plan válido", str(exc)) from exc
        plans[built.id] = built
        while len(plans) > MAX_PROPOSALS:
            plans.popitem(last=False)
        return _plan_out(built)

    @app.get("/v1/ai/plans/{plan_id}", operation_id="getPlan")
    def get_plan(plan_id: str, _: Authed) -> PlanOut:
        found = plans.get(plan_id)
        if found is None:
            raise ApiError(404, "No existe", "Plan no encontrado o caducado")
        return _plan_out(found)

    @app.delete("/v1/ai/plans/{plan_id}", operation_id="discardPlan", status_code=204)
    def discard_plan(plan_id: str, _: Authed) -> None:
        if plans.pop(plan_id, None) is None:
            raise ApiError(404, "No existe", "Plan no encontrado o caducado")

    @app.post("/v1/ai/plans/{plan_id}/apply", operation_id="applyPlan")
    def apply_plan(plan_id: str, _: Authed, body: PlanApplyIn | None = None) -> TimelineOut:
        found = plans.get(plan_id)
        if found is None:
            raise ApiError(404, "No existe", "Plan no encontrado o caducado")
        through = body.through if body else None
        if through is not None and through > len(found.steps):
            raise ApiError(422, "Paso no válido", "El plan no tiene tantos pasos")
        try:
            proposal = found.proposal(through)
        except AIDividError as exc:
            raise ApiError(422, "Nada que aplicar", str(exc)) from exc
        service.apply_proposal(proposal)  # 409 si el proyecto cambió; una sola transacción
        plans.pop(plan_id, None)
        timeline, can_undo, can_redo = service.timeline()
        return TimelineOut.model_validate(
            {**timeline_to_dict(timeline), "can_undo": can_undo, "can_redo": can_redo}
        )

    @app.post("/v1/ai/transcript-words", operation_id="transcribeWords")
    def transcript_words(body: TranscribeIn, _: Authed) -> TranscriptWordsOut:
        try:
            segments = segments_of(body.media_id, body.language)
        except AIUnavailableError as exc:
            raise ApiError(503, "IA no disponible", str(exc)) from exc
        words = [w for s in segments for w in s.words]
        return TranscriptWordsOut(
            media_id=body.media_id,
            word_count=len(words),
            words=[
                TranscriptWordOut(index=n, text=w.text.strip(), start=w.start, end=w.end)
                for n, w in enumerate(words)
            ],
        )

    @app.post(
        "/v1/ai/transcript-edit-proposals", operation_id="proposeTranscriptEdit", status_code=201
    )
    def transcript_edit(body: TranscriptEditIn, _: Authed) -> ProposalOut:
        timeline = service.timeline()[0]
        try:
            clip = timeline.find_clip(body.clip_id)[1]
            words = [w for s in segments_of(clip.media_id, body.language) for w in s.words]
            if len(words) != body.word_count:
                raise ApiError(409, "Transcripción distinta", "Vuelve a pedir las palabras")
            commands = transcript_cuts(
                timeline, clip.id, words, [(r.first, r.last) for r in body.ranges]
            )
        except AIUnavailableError as exc:
            raise ApiError(503, "IA no disponible", str(exc)) from exc
        except AIDividError as exc:
            raise ApiError(422, "No se pudo editar por transcripción", str(exc)) from exc
        return propose("transcript-edit", "Borrar texto de la transcripción", commands)

    @app.post("/v1/ai/first-cut-proposals", operation_id="proposeFirstCut", status_code=201)
    def first_cut_route(body: FirstCutIn, _: Authed) -> ProposalOut:
        if body.order == "auto" and llm is None:
            raise ApiError(503, "Sin modelo de lenguaje", "Usa order=given o configura un LLM")
        if len(set(body.media_ids)) != len(body.media_ids):
            raise ApiError(422, "Medios repetidos", "Cada medio puede aparecer una sola vez")
        timeline = service.timeline()[0]
        refs = [service.media(i) for i in body.media_ids]
        if body.order == "auto" and llm is not None:
            by_id = {r.id: r for r in refs}
            refs = [by_id[i] for i in order_media_with_llm(llm, refs)]
        try:
            items = [
                (r, silences_of(r.path, body.threshold_db, body.min_silence_s, r.duration_s))
                for r in refs
            ]
            result = first_cut(timeline, items, body.target_duration_s)
        except AIUnavailableError as exc:
            raise ApiError(503, "Falta una herramienta", str(exc)) from exc
        except (EditingError, SilenceError) as exc:
            raise ApiError(422, "No se pudo proponer el primer corte", str(exc)) from exc
        title = f"Primer corte automático ({result.kept_s:.0f} s de {result.source_s:.0f} s)"
        return propose("first-cut", title, result.commands)

    @app.post("/v1/multicam/sync-proposals", operation_id="proposeMulticamSync", status_code=201)
    def multicam(body: SyncProposalIn, _: Authed) -> ProposalOut:
        timeline = service.timeline()[0]
        try:
            ffmpeg = find_tool("ffmpeg")
            ref_clip = timeline.find_clip(body.reference_clip_id)[1]
            reference = decode_mono(ffmpeg, service.media(ref_clip.media_id).path)
            commands: list[Command] = []
            for clip_id in body.clip_ids:
                clip = timeline.find_clip(clip_id)[1]
                other = decode_mono(ffmpeg, service.media(clip.media_id).path)
                offset, confidence = estimate_offset(reference, other)
                if confidence < MIN_SYNC_CONFIDENCE:
                    raise SyncError(f"confianza insuficiente para {clip_id!r} ({confidence:.2f})")
                shift = round(offset * timeline.fps[0] / timeline.fps[1])
                start = ref_clip.start + (ref_clip.source_in - clip.source_in) - shift
                if start < 0:
                    raise SyncError(f"{clip_id!r} quedaría antes del inicio; mueve la referencia")
                commands.append(Command("move_clip", {"clip_id": clip_id, "start": start}))
        except ToolMissingError as exc:
            raise ApiError(503, "Falta ffmpeg", str(exc)) from exc
        except AIDividError as exc:
            raise ApiError(422, "No se pudo sincronizar", str(exc)) from exc
        return propose("multicam-sync", "Sincronizar cámaras por audio", commands)

    @app.get("/v1/interchange/{fmt}", operation_id="exportInterchange")
    def export_interchange(fmt: str, _: Authed) -> InterchangeOut:
        timeline = service.timeline()[0]
        project = service.project()
        media = {m.id: m for m in project.media}
        names = {m.id: Path(m.path).name for m in project.media}
        try:
            if fmt == "edl":
                text = timeline_to_edl(timeline, names, project.name)
                return InterchangeOut(format="edl", filename="proyecto.edl", text=text)
            if fmt == "fcpxml":
                text = timeline_to_fcpxml(timeline, media, names, project.name,
                                          project.settings.resolution)  # fmt: skip
                return InterchangeOut(format="fcpxml", filename="proyecto.fcpxml", text=text)
            if fmt == "otio":
                text = timeline_to_otio(timeline, project.name)
                return InterchangeOut(format="otio", filename="proyecto.otio", text=text)
        except AIDividError as exc:
            raise ApiError(422, "No se puede exportar", str(exc)) from exc
        raise ApiError(404, "Formato desconocido", "Usa edl, fcpxml u otio")

    @app.post("/v1/interchange/import", operation_id="importInterchange", status_code=201)
    def import_interchange(body: InterchangeImportIn, _: Authed) -> ProposalOut:
        timeline = service.timeline()[0]
        project = service.project()
        resolve: dict[str, str] = {}
        for m in project.media:
            name = Path(m.path).name
            resolve[name] = m.id
            resolve[m.path] = m.id
            resolve[reel_name(name)] = m.id
        try:
            if body.format == "edl":
                events = parse_edl(body.text, timeline.fps)
                clips = [
                    ImportedClip(e.track_id, e.kind, e.clip_name or e.reel, e.start,
                                 e.source_in, e.duration, e.speed)
                    for e in events
                ]  # fmt: skip
            else:
                clips = parse_fcpxml(body.text, timeline.fps)
            commands = build_commands(timeline, clips, resolve)
        except AIDividError as exc:
            raise ApiError(422, "No se puede importar", str(exc)) from exc
        return propose("import-" + body.format, "Importar " + body.format.upper(), commands)

    @app.post("/v1/qc", operation_id="runQC")
    def run_qc(_: Authed) -> QCReport:
        timeline = service.timeline()[0]
        media = {m.id: m for m in service.project().media}
        try:
            found = check_timeline(timeline, media, find_tool("ffmpeg"))
        except ToolMissingError as exc:
            raise ApiError(503, "Falta ffmpeg", str(exc)) from exc
        issues = [QCIssueOut(severity=i.severity, code=i.code, message=i.message,  # type: ignore[arg-type]
                             clip_id=i.clip_id) for i in found]  # fmt: skip
        return QCReport(ok=not any(i.severity == "error" for i in issues), issues=issues)

    @app.get("/v1/ai/proposals/{proposal_id}", operation_id="getProposal")
    def get_proposal(proposal_id: str, _: Authed) -> ProposalOut:
        found = proposals.get(proposal_id)
        if found is None:
            raise ApiError(404, "No existe", "Propuesta no encontrada o caducada")
        return _out(found)

    @app.post("/v1/ai/proposals/{proposal_id}/apply", operation_id="applyProposal")
    def apply(proposal_id: str, _: Authed) -> TimelineOut:
        found = proposals.pop(proposal_id, None)
        if found is None:
            raise ApiError(404, "No existe", "Propuesta no encontrada o caducada")
        service.apply_proposal(found)
        timeline, can_undo, can_redo = service.timeline()
        return TimelineOut.model_validate(
            {**timeline_to_dict(timeline), "can_undo": can_undo, "can_redo": can_redo}
        )
