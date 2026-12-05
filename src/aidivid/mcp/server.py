"""Servidor MCP local por stdio (F-27): las herramientas son comandos del timeline validados.

* Habla JSON-RPC 2.0 por stdin/stdout (un mensaje por línea); los registros van a stderr.
* Opera solo sobre el proyecto indicado: no escribe configuraciones de otras aplicaciones ni
  toca archivos fuera de la carpeta del proyecto.
* Todo lo que recibe del agente se valida con tipos estrictos; todo lo que devuelve (nombres de
  medios, textos) es dato JSON, no instrucciones.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import IO, Any

from aidivid import __version__
from aidivid.ai.copilot import CopilotError, check_arg
from aidivid.core.timeline import timeline_to_dict
from aidivid.server.problems import ApiError
from aidivid.server.service import ProjectService

PROTOCOL = "2024-11-05"
MAX_LINE = 1_000_000
ID_RE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
JSON_TYPES = {str: "string", int: "integer", float: "number", bool: "boolean"}


@dataclass(frozen=True)
class McpTool:
    name: str
    description: str
    op: str | None
    args: Mapping[str, type]
    required: tuple[str, ...] = ()

    def schema(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "inputSchema": {
                "type": "object",
                "properties": {k: {"type": JSON_TYPES[v]} for k, v in self.args.items()},
                "required": list(self.required),
                "additionalProperties": False,
            },
        }


def _op(name: str, text: str, args: Mapping[str, type], required: tuple[str, ...]) -> McpTool:
    return McpTool(name, text, name, args, required)


TOOLS: tuple[McpTool, ...] = (
    McpTool("get_timeline", "Devuelve el timeline actual (pistas, clips, marcadores).", None, {}),
    McpTool("list_media", "Lista los medios importados (id, tipo, duración).", None, {}),
    McpTool("undo", "Deshace el último cambio.", None, {}),
    McpTool("redo", "Rehace el último cambio deshecho.", None, {}),
    McpTool("save_project", "Guarda el proyecto en su carpeta.", None, {}),
    _op("add_track", "Añade una pista.", {"id": str, "kind": str}, ("id", "kind")),
    _op(
        "insert_clip",
        "Inserta un clip de un medio importado (tiempos en fotogramas).",
        {
            "id": str,
            "track_id": str,
            "media_id": str,
            "start": int,
            "source_in": int,
            "duration": int,
        },
        ("id", "track_id", "media_id", "start", "source_in", "duration"),
    ),
    _op(
        "split_clip",
        "Divide un clip en un fotograma.",
        {"clip_id": str, "at": int, "new_id": str},
        ("clip_id", "at", "new_id"),
    ),
    _op(
        "move_clip",
        "Mueve un clip.",
        {"clip_id": str, "start": int, "track_id": str},
        ("clip_id", "start"),
    ),
    _op(
        "delete_clip",
        "Elimina un clip (ripple opcional).",
        {"clip_id": str, "ripple": bool},
        ("clip_id",),
    ),
    _op(
        "add_marker", "Añade un marcador.", {"id": str, "frame": int, "label": str}, ("id", "frame")
    ),
    _op(
        "add_caption",
        "Añade un subtítulo o título.",
        {"id": str, "text": str, "start": int, "duration": int, "style": str},
        ("id", "text", "start", "duration"),
    ),
    _op(
        "set_clip_gain",
        "Ganancia de un clip en dB.",
        {"clip_id": str, "gain_db": float},
        ("clip_id", "gain_db"),
    ),
)
BY_NAME = {t.name: t for t in TOOLS}


def _validate(tool: McpTool, args: object) -> dict[str, object]:
    if not isinstance(args, dict):
        raise CopilotError("los argumentos deben ser un objeto")
    if set(args) - set(tool.args) or set(tool.required) - set(args):
        raise CopilotError(f"argumentos no válidos para {tool.name}")
    clean = {k: check_arg(tool.name, k, tool.args[k], v) for k, v in args.items()}
    for key in ("id", "new_id", "clip_id", "track_id", "media_id"):
        if key in clean and not ID_RE.match(str(clean[key])):
            raise CopilotError(f"{key} tiene un formato no válido")
    return clean


def _base_name(path: str) -> str:
    return path.replace("\\", "/").rsplit("/", 1)[-1]


class McpServer:
    def __init__(self, service: ProjectService) -> None:
        self._service = service

    # -------------------------------------------------------------- herramientas
    def _call(self, name: str, args: object) -> object:
        tool = BY_NAME.get(name)
        if tool is None:
            raise CopilotError("herramienta desconocida")
        clean = _validate(tool, args)
        service = self._service
        if tool.op is not None:
            service.execute({"op": tool.op, "args": clean})
            timeline = service.timeline()[0]
            return {"ok": True, "duration_frames": timeline.duration}
        if name == "get_timeline":
            timeline, can_undo, can_redo = service.timeline()
            return {**timeline_to_dict(timeline), "can_undo": can_undo, "can_redo": can_redo}
        if name == "list_media":
            return [
                {
                    "id": m.id,
                    "kind": m.kind,
                    "duration_s": m.duration_s,
                    "name": m.path.replace("\\", "/").split("/")[-1],
                }
                for m in service.list_media()
            ]
        if name == "undo":
            service.undo()
        elif name == "redo":
            service.redo()
        else:
            service.save()
        return {"ok": True}

    # ----------------------------------------------------------------- protocolo
    def _tools_call(self, params: object) -> dict[str, Any]:
        if not isinstance(params, dict) or not isinstance(params.get("name"), str):
            raise ValueError("parámetros no válidos")
        try:
            result = self._call(params["name"], params.get("arguments", {}))
            text, is_error = json.dumps(result, ensure_ascii=False), False
        except (CopilotError, ApiError) as exc:
            text, is_error = str(getattr(exc, "detail", None) or exc), True
        return {"content": [{"type": "text", "text": text}], "isError": is_error}

    def handle(self, message: Mapping[str, Any]) -> dict[str, Any] | None:
        method, ident = message.get("method"), message.get("id")
        if method is None or ident is None:  # respuesta, ruido o notificación
            return None
        result: object
        if method == "initialize":
            result = {
                "protocolVersion": PROTOCOL,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "aidivid", "version": __version__},
            }
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": [t.schema() for t in TOOLS]}
        elif method == "tools/call":
            try:
                result = self._tools_call(message.get("params"))
            except ValueError as exc:
                return _error(ident, -32602, str(exc))
        else:
            return _error(ident, -32601, "método no soportado")
        return {"jsonrpc": "2.0", "id": ident, "result": result}

    def serve(self, stdin: IO[str], stdout: IO[str]) -> None:
        for line in stdin:
            if not line.strip():
                continue
            reply: dict[str, Any] | None
            if len(line) > MAX_LINE:
                reply = _error(None, -32600, "mensaje demasiado grande")
            else:
                try:
                    message = json.loads(line)
                except json.JSONDecodeError:
                    reply = _error(None, -32700, "JSON no válido")
                else:
                    reply = self.handle(message) if isinstance(message, dict) else None
            if reply is not None:
                stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
                stdout.flush()


def _error(ident: object, code: int, text: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": ident, "error": {"code": code, "message": text}}
