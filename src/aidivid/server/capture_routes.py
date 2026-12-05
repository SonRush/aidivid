"""Rutas de captura de pantalla/micrófono (F-24). Solo graba cuando el usuario lo pide."""

from __future__ import annotations

import platform
import uuid
from collections.abc import Callable
from pathlib import Path

from fastapi import FastAPI

from aidivid.capture.screen import CaptureError, Recorder, Region, build_record_args
from aidivid.media.tools import ToolMissingError, find_tool
from aidivid.server.models import CaptureOut, CaptureStartIn, MediaOut
from aidivid.server.outputs import media_out
from aidivid.server.problems import ApiError
from aidivid.server.security import Authed
from aidivid.server.service import ProjectService

RecorderFactory = Callable[[Path, CaptureStartIn], Recorder]
MAX_ACTIVE = 1


def default_factory(output: Path, body: CaptureStartIn) -> Recorder:
    if platform.system() != "Windows":
        raise ApiError(
            501, "No disponible", "La captura de pantalla solo está en Windows (por ahora)"
        )
    region = Region(**body.region.model_dump()) if body.region else None
    args = build_record_args(
        find_tool("ffmpeg"), output, fps=body.fps, microphone=body.microphone, region=region
    )
    return Recorder(args)


def install_capture_routes(
    app: FastAPI, service: ProjectService, factory: RecorderFactory = default_factory
) -> None:
    active: dict[str, tuple[Recorder, Path]] = {}

    @app.post("/v1/captures", operation_id="startCapture", status_code=201)
    def start(body: CaptureStartIn, _: Authed) -> CaptureOut:
        if len(active) >= MAX_ACTIVE:
            raise ApiError(409, "Ya hay una grabación", "Detén la grabación actual primero")
        folder = service.folder() / "captures"
        folder.mkdir(exist_ok=True)
        capture_id = str(uuid.uuid4())
        output = folder / f"{capture_id}.mkv"
        try:
            recorder = factory(output, body)
            recorder.start()
        except (CaptureError, ToolMissingError, OSError) as exc:
            raise ApiError(422, "No se pudo iniciar la captura", str(exc)) from exc
        active[capture_id] = (recorder, output)
        return CaptureOut(id=capture_id, status="recording")

    @app.post("/v1/captures/{capture_id}/stop", operation_id="stopCapture")
    def stop(capture_id: str, _: Authed) -> MediaOut:
        found = active.pop(capture_id, None)
        if found is None:
            raise ApiError(404, "No existe", "Grabación no encontrada")
        recorder, output = found
        try:
            recorder.stop()
        except CaptureError as exc:
            raise ApiError(409, "No se pudo detener", str(exc)) from exc
        return media_out(service.import_media(str(output)))
