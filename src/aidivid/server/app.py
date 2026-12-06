"""Aplicación FastAPI local. El contrato es `contracts/openapi.yaml` (fuente única)."""

from __future__ import annotations

import mimetypes
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from aidivid import __version__
from aidivid.ai.providers import LLM, Transcriber
from aidivid.ai.toolbox import AITools
from aidivid.core.timeline import Timeline, timeline_to_dict
from aidivid.media.tools import ToolMissingError
from aidivid.render.profiles import PROFILES, available_encoders, candidate_encoders
from aidivid.server.ai_routes import install_ai_routes
from aidivid.server.capture_routes import RecorderFactory, default_factory, install_capture_routes
from aidivid.server.exports import ExportJob, ExportManager
from aidivid.server.models import (
    FPS_CHOICES,
    CommandIn,
    CreateExport,
    CreateProject,
    ExportOut,
    Health,
    ImportMedia,
    LutOut,
    MediaOut,
    OpenProject,
    ProfileOut,
    ProjectOut,
    ProxyOut,
    TimelineOut,
    TransactionIn,
)
from aidivid.server.outputs import media_out as _media_out
from aidivid.server.problems import ApiError, install_handlers
from aidivid.server.security import (
    COOKIE_NAME,
    Authed,
    AuthedMedia,
    Credentials,
    security_middleware,
)
from aidivid.server.service import Opened, ProjectService
from aidivid.server.tools_routes import install_tools_routes

FALLBACK_PAGE = (
    "<!doctype html><meta charset=utf-8><title>AIDivid</title>"
    "<h1>AIDivid</h1><p>La interfaz no está compilada. Ejecuta <code>pnpm install &amp;&amp; "
    "pnpm build</code> en <code>apps/ui</code> y recarga.</p>"
)


def _project_out(opened: Opened) -> ProjectOut:
    p = opened.project
    return ProjectOut(
        id=p.id,
        name=p.name,
        schema_version=p.schema_version,
        recovered_commands=opened.recovered_commands,
    )


def _timeline_out(timeline: Timeline, can_undo: bool, can_redo: bool) -> TimelineOut:
    data = timeline_to_dict(timeline)
    return TimelineOut.model_validate({**data, "can_undo": can_undo, "can_redo": can_redo})


def _export_out(job: ExportJob) -> ExportOut:
    return ExportOut(
        id=job.id,
        profile=job.profile,
        status=job.status,
        progress=round(job.progress, 4),
        error=job.error,
        encoder=job.encoder,
        duration_s=job.duration_s,
        output=str(job.output) if job.output else None,
    )


MAX_UPLOAD_BYTES = 8 * 1024**3
SIMPLE_NAME = re.compile(r"^[\w .()\-]{1,120}$")


def _check_output(body: CreateExport, extension: str, exports_dir: Path | None = None) -> Path:
    out = Path(body.output)
    if exports_dir is not None and not out.is_absolute() and "\0" not in body.output:
        # Solo un nombre: se guarda en <proyecto>/exports/ (la extensión se añade sola).
        name = body.output if out.suffix.lower() == extension else body.output + extension
        if not SIMPLE_NAME.match(name[: -len(extension)]) or out.name != body.output:
            raise ApiError(422, "Nombre no válido", "Usa letras, números, espacios, - o _")
        exports_dir.mkdir(exist_ok=True)
        out = exports_dir / name
    if not out.is_absolute() or "\x00" in body.output:
        raise ApiError(422, "Salida no válida", "La ruta de salida debe ser absoluta")
    if out.suffix.lower() != extension:
        raise ApiError(422, "Salida no válida", f"La extensión debe ser {extension}")
    if not out.parent.is_dir():
        raise ApiError(422, "Salida no válida", "La carpeta de destino no existe")
    if out.exists() and not body.overwrite:
        raise ApiError(409, "El archivo ya existe", "Usa overwrite para reemplazarlo")
    return out


def create_app(
    token: str,
    ui_dir: Path | None = None,
    *,
    transcriber: Transcriber | None = None,
    llm: LLM | None = None,
    tools: AITools | None = None,
    recorder_factory: RecorderFactory = default_factory,
) -> FastAPI:
    """Crea la aplicación con su token efímero y, opcionalmente, la UI compilada."""
    exports = ExportManager()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        exports.shutdown()

    app = FastAPI(
        lifespan=lifespan,
        title="AIDivid local API",
        version=__version__,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.credentials = Credentials(token)
    app.state.service = ProjectService()
    app.middleware("http")(security_middleware)
    install_handlers(app)
    service: ProjectService = app.state.service
    ai_tools = tools or AITools()
    engine = transcriber or ai_tools.transcriber
    install_ai_routes(app, service, engine, llm, ai_tools)
    install_tools_routes(app, service, ai_tools)
    install_capture_routes(app, service, recorder_factory)
    app.state.exports = exports

    @app.get("/health", operation_id="getHealth", response_model=Health)
    def get_health() -> Health:
        return Health(version=__version__)

    @app.post("/v1/session", operation_id="createSession", status_code=204)
    def create_session(request: Request, response: Response, _: Authed) -> None:
        creds: Credentials = request.app.state.credentials
        response.set_cookie(COOKIE_NAME, creds.cookie, httponly=True, samesite="strict", path="/")

    @app.post("/v1/projects", operation_id="createProject", status_code=201)
    def create_project(body: CreateProject, _: Authed) -> ProjectOut:
        return _project_out(service.create(body.folder, body.name, FPS_CHOICES[body.fps]))

    @app.post("/v1/projects/open", operation_id="openProject")
    def open_project(body: OpenProject, _: Authed) -> ProjectOut:
        return _project_out(service.open(body.folder))

    @app.post("/v1/projects/current/save", operation_id="saveProject", status_code=204)
    def save_project(_: Authed) -> None:
        service.save()

    @app.get("/v1/media", operation_id="listMedia")
    def list_media(_: Authed) -> list[MediaOut]:
        return [_media_out(m) for m in service.list_media()]

    @app.post("/v1/media", operation_id="importMedia", status_code=201)
    def import_media(body: ImportMedia, _: Authed) -> MediaOut:
        return _media_out(service.import_media(body.path))

    @app.post("/v1/media/upload", operation_id="uploadMedia", status_code=201)
    async def upload_media(request: Request, name: str, _: Authed) -> MediaOut:
        target = service.new_media_path(name)
        written = 0
        try:
            with target.open("wb") as handle:
                async for chunk in request.stream():
                    written += len(chunk)
                    if written > MAX_UPLOAD_BYTES:
                        raise ApiError(413, "Archivo demasiado grande", "Máximo 8 GiB")
                    handle.write(chunk)
            ref = await run_in_threadpool(service.import_media, str(target))
        except BaseException:
            target.unlink(missing_ok=True)
            raise
        return _media_out(ref)

    @app.post("/v1/luts", operation_id="importLut", status_code=201)
    def import_lut(body: ImportMedia, _: Authed) -> LutOut:
        return LutOut(name=service.import_lut(body.path))

    @app.get("/v1/media/{media_id}/thumbnail", operation_id="getThumbnail")
    def get_thumbnail(media_id: str, _: AuthedMedia) -> FileResponse:
        return FileResponse(service.thumbnail(media_id), media_type="image/jpeg")

    @app.get("/v1/media/{media_id}/stream", operation_id="streamMedia")
    def stream_media(media_id: str, _: AuthedMedia, proxy: bool = False) -> FileResponse:
        ref = service.media(media_id)
        path = Path(ref.path)
        lighter = service.proxy_file(media_id) if proxy else None
        if lighter is not None:  # previsualización ligera; la exportación usa el original
            return FileResponse(lighter, media_type="video/mp4")
        if not path.is_file():
            raise ApiError(404, "No existe", "El archivo del medio ya no está en su ruta")
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        return FileResponse(path, media_type=mime)  # Starlette atiende Range y 416

    @app.get("/v1/scopes", operation_id="getScope")
    def get_scope(
        _: AuthedMedia, kind: Literal["waveform", "vectorscope", "histogram"], frame: int = 0
    ) -> FileResponse:
        return FileResponse(service.scope(kind, max(0, frame)), media_type="image/png")

    @app.post("/v1/media/{media_id}/proxy", operation_id="createProxy", status_code=202)
    def create_proxy(media_id: str, _: Authed) -> ProxyOut:
        return ProxyOut(status=service.start_proxy(media_id))  # type: ignore[arg-type]

    @app.get("/v1/media/{media_id}/proxy", operation_id="getProxy")
    def get_proxy(media_id: str, _: Authed) -> ProxyOut:
        return ProxyOut(status=service.proxy_status(media_id))  # type: ignore[arg-type]

    @app.get("/v1/media/{media_id}/waveform", operation_id="getWaveform")
    def get_waveform(media_id: str, _: AuthedMedia) -> FileResponse:
        return FileResponse(service.waveform(media_id), media_type="image/png")

    @app.get("/v1/timeline", operation_id="getTimeline")
    def get_timeline(_: Authed) -> TimelineOut:
        return _timeline_out(*service.timeline())

    @app.post("/v1/commands", operation_id="applyCommand")
    def apply_command(body: CommandIn, _: Authed) -> TimelineOut:
        service.execute(body.model_dump())
        return _timeline_out(*service.timeline())

    @app.post("/v1/commands/transaction", operation_id="applyTransaction")
    def apply_transaction(body: TransactionIn, _: Authed) -> TimelineOut:
        service.transaction([c.model_dump() for c in body.commands])
        return _timeline_out(*service.timeline())

    @app.post("/v1/undo", operation_id="undo")
    def undo(_: Authed) -> TimelineOut:
        service.undo()
        return _timeline_out(*service.timeline())

    @app.post("/v1/redo", operation_id="redo")
    def redo(_: Authed) -> TimelineOut:
        service.redo()
        return _timeline_out(*service.timeline())

    @app.get("/v1/export-profiles", operation_id="listExportProfiles")
    def list_profiles(_: Authed) -> list[ProfileOut]:
        try:
            have = available_encoders()
        except (ToolMissingError, OSError):
            have = frozenset()
        return [
            ProfileOut(
                id=p.id,
                label=p.label,
                container=p.container,
                extension=p.extension,
                available=bool(candidate_encoders(p, have)),
            )
            for p in PROFILES.values()
        ]

    @app.post("/v1/exports", operation_id="createExport", status_code=202)
    def create_export(body: CreateExport, _: Authed) -> ExportOut:
        profile = PROFILES.get(body.profile)
        if profile is None:
            raise ApiError(422, "Perfil desconocido", body.profile)
        output = _check_output(body, profile.extension, service.folder() / "exports")
        return _export_out(
            exports.submit(service.render_plan(), profile, output, body.loudness_lufs)
        )

    @app.get("/v1/exports", operation_id="listExports")
    def list_exports(_: Authed) -> list[ExportOut]:
        return [_export_out(j) for j in exports.list()]

    @app.get("/v1/exports/{job_id}", operation_id="getExport")
    def get_export(job_id: str, _: Authed) -> ExportOut:
        job = exports.get(job_id)
        if job is None:
            raise ApiError(404, "No existe", "Exportación no encontrada")
        return _export_out(job)

    @app.delete("/v1/exports/{job_id}", operation_id="cancelExport")
    def cancel_export(job_id: str, _: Authed) -> ExportOut:
        job = exports.cancel(job_id)
        if job is None:
            raise ApiError(404, "No existe", "Exportación no encontrada")
        return _export_out(job)

    if ui_dir is not None and (ui_dir / "index.html").is_file():
        app.mount("/", StaticFiles(directory=ui_dir, html=True), name="ui")
    else:

        @app.get("/", include_in_schema=False)
        def fallback() -> HTMLResponse:
            return HTMLResponse(FALLBACK_PAGE)

    return app
