"""Aplicación FastAPI local. El contrato es `contracts/openapi.yaml` (fuente única)."""

from __future__ import annotations

import mimetypes
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from aidivid import __version__
from aidivid.core.project import MediaRef
from aidivid.server.models import (
    CreateProject,
    Health,
    ImportMedia,
    MediaOut,
    OpenProject,
    ProjectOut,
)
from aidivid.server.problems import ApiError, install_handlers
from aidivid.server.security import (
    COOKIE_NAME,
    Authed,
    AuthedMedia,
    Credentials,
    security_middleware,
)
from aidivid.server.service import ProjectService

FALLBACK_PAGE = (
    "<!doctype html><meta charset=utf-8><title>AIDivid</title>"
    "<h1>AIDivid</h1><p>La interfaz no está compilada. Ejecuta <code>pnpm install &amp;&amp; "
    "pnpm build</code> en <code>apps/ui</code> y recarga.</p>"
)


def _media_out(ref: MediaRef) -> MediaOut:
    return MediaOut(
        id=ref.id,
        kind=ref.kind,
        fingerprint=ref.fingerprint,
        duration_s=ref.duration_s,
        width=ref.width,
        height=ref.height,
        video_codec=ref.video_codec,
        audio_codec=ref.audio_codec,
    )


def create_app(token: str, ui_dir: Path | None = None) -> FastAPI:
    """Crea la aplicación con su token efímero y, opcionalmente, la UI compilada."""
    app = FastAPI(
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

    @app.get("/health", operation_id="getHealth", response_model=Health)
    def get_health() -> Health:
        return Health(version=__version__)

    @app.post("/v1/session", operation_id="createSession", status_code=204)
    def create_session(request: Request, response: Response, _: Authed) -> None:
        creds: Credentials = request.app.state.credentials
        response.set_cookie(COOKIE_NAME, creds.cookie, httponly=True, samesite="strict", path="/")

    @app.post("/v1/projects", operation_id="createProject", status_code=201)
    def create_project(body: CreateProject, _: Authed) -> ProjectOut:
        p = service.create(body.folder, body.name)
        return ProjectOut(id=p.id, name=p.name, schema_version=p.schema_version)

    @app.post("/v1/projects/open", operation_id="openProject")
    def open_project(body: OpenProject, _: Authed) -> ProjectOut:
        p = service.open(body.folder)
        return ProjectOut(id=p.id, name=p.name, schema_version=p.schema_version)

    @app.post("/v1/projects/current/save", operation_id="saveProject", status_code=204)
    def save_project(_: Authed) -> None:
        service.save()

    @app.get("/v1/media", operation_id="listMedia")
    def list_media(_: Authed) -> list[MediaOut]:
        return [_media_out(m) for m in service.list_media()]

    @app.post("/v1/media", operation_id="importMedia", status_code=201)
    def import_media(body: ImportMedia, _: Authed) -> MediaOut:
        return _media_out(service.import_media(body.path))

    @app.get("/v1/media/{media_id}/thumbnail", operation_id="getThumbnail")
    def get_thumbnail(media_id: str, _: AuthedMedia) -> FileResponse:
        return FileResponse(service.thumbnail(media_id), media_type="image/jpeg")

    @app.get("/v1/media/{media_id}/stream", operation_id="streamMedia")
    def stream_media(media_id: str, _: AuthedMedia) -> FileResponse:
        ref = service.media(media_id)
        path = Path(ref.path)
        if not path.is_file():
            raise ApiError(404, "No existe", "El archivo del medio ya no está en su ruta")
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        return FileResponse(path, media_type=mime)  # Starlette atiende Range y 416

    if ui_dir is not None and (ui_dir / "index.html").is_file():
        app.mount("/", StaticFiles(directory=ui_dir, html=True), name="ui")
    else:

        @app.get("/", include_in_schema=False)
        def fallback() -> HTMLResponse:
            return HTMLResponse(FALLBACK_PAGE)

    return app
