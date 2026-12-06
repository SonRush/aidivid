"""Rutas de herramientas de IA que generan archivos o búsquedas (F-17…F-20, local, sin red).

Las salidas se escriben siempre dentro de `<proyecto>/ai-output/` con nombres que elige el
servidor (nunca rutas del cliente). Sin modelo cargado cada ruta responde 503.
"""

from __future__ import annotations

import time
from pathlib import Path

from fastapi import FastAPI

from aidivid.ai.providers import AIUnavailableError
from aidivid.ai.stems import replace_audio
from aidivid.ai.toolbox import AITools
from aidivid.media.tools import ToolMissingError, find_tool
from aidivid.server.models import (
    GeneratedFiles,
    MediaIdIn,
    SpeechIn,
    VisualHit,
    VisualSearchIn,
    VisualSearchOut,
)
from aidivid.server.problems import ApiError
from aidivid.server.security import Authed
from aidivid.server.service import ProjectService

OUTPUT_DIR = "ai-output"


def _out_dir(service: ProjectService) -> Path:
    folder = service.folder() / OUTPUT_DIR
    folder.mkdir(exist_ok=True)
    return folder


def _stamp() -> str:
    return f"{time.strftime('%Y%m%d-%H%M%S')}-{time.time_ns() % 1_000_000:06d}"


def install_tools_routes(app: FastAPI, service: ProjectService, tools: AITools) -> None:
    def unavailable(what: str) -> ApiError:
        return ApiError(503, f"Sin modelo de {what}", "Instala el extra y el modelo local")

    def failed(exc: AIUnavailableError) -> ApiError:
        return ApiError(422, "No se pudo procesar", str(exc))

    @app.post("/v1/ai/visual-search", operation_id="searchVisual")
    def visual_search(body: VisualSearchIn, _: Authed) -> VisualSearchOut:
        if tools.searcher is None:
            raise unavailable("búsqueda visual")
        ref = service.media(body.media_id)
        try:
            hits = tools.searcher.find(Path(ref.path), body.query, body.k, body.every_s)
        except AIUnavailableError as exc:
            raise failed(exc) from exc
        return VisualSearchOut(hits=[VisualHit(seconds=s, score=c) for s, c in hits])

    @app.post("/v1/ai/stems", operation_id="separateStems", status_code=201)
    def stems(body: MediaIdIn, _: Authed) -> GeneratedFiles:
        if tools.stems is None:
            raise unavailable("separación de pistas")
        ref = service.media(body.media_id)
        out = _out_dir(service) / f"stems-{_stamp()}"
        out.mkdir()
        try:
            parts = tools.stems.separate(Path(ref.path), out, voice_and_rest=True)
            stem = Path(ref.path).stem
            files = {  # nombres en español: <medio>-voz.wav y <medio>-otros.wav
                "voz": parts["vocals"].replace(out / f"{stem}-voz.wav"),
                "otros": parts["rest"].replace(out / f"{stem}-otros.wav"),
            }
            if ref.kind == "video":
                # Videos con solo la voz y con todo menos la voz (misma imagen, sin recodificar).
                ffmpeg = find_tool("ffmpeg")
                files["video-solo-voz"] = replace_audio(
                    ffmpeg, Path(ref.path), files["voz"], out / f"{stem}-solo-voz.mp4"
                )
                files["video-sin-voz"] = replace_audio(
                    ffmpeg, Path(ref.path), files["otros"], out / f"{stem}-sin-voz.mp4"
                )
        except ToolMissingError as exc:
            raise ApiError(503, "Falta ffmpeg", str(exc)) from exc
        except AIUnavailableError as exc:
            raise failed(exc) from exc
        return GeneratedFiles(files=[str(p) for p in files.values()])

    @app.post("/v1/ai/background-removal", operation_id="removeBackground", status_code=201)
    def background(body: MediaIdIn, _: Authed) -> GeneratedFiles:
        if tools.matting is None:
            raise unavailable("quitar fondo")
        ref = service.media(body.media_id)
        if ref.kind != "image":
            raise ApiError(422, "Solo para imágenes", "Quitar fondo solo funciona con imágenes")
        target = _out_dir(service) / f"sin-fondo-{_stamp()}.png"
        try:
            done = tools.matting.remove(Path(ref.path), target)
        except AIUnavailableError as exc:
            raise failed(exc) from exc
        return GeneratedFiles(files=[str(done)])

    @app.post("/v1/ai/speech", operation_id="synthesizeSpeech", status_code=201)
    def speech(body: SpeechIn, _: Authed) -> GeneratedFiles:
        if tools.speech is None:
            raise unavailable("voz")
        target = _out_dir(service) / f"voz-{_stamp()}.wav"
        try:
            done = tools.speech.synthesize(body.text, target)
        except AIUnavailableError as exc:
            raise failed(exc) from exc
        return GeneratedFiles(files=[str(done)])
