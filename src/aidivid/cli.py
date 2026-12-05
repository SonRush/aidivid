"""Interfaz de línea de comandos de AIDivid."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from aidivid import __version__
from aidivid.doctor import exit_code, render_json, render_text, run_checks


def build_parser() -> argparse.ArgumentParser:
    """Construye el analizador de argumentos."""
    parser = argparse.ArgumentParser(
        prog="aidivid",
        description="AIDivid (AI Director Video): editor de video con IA local y sin cuentas.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    doctor = sub.add_parser("doctor", help="diagnostico local (sin red)")
    doctor.add_argument("--json", action="store_true", help="salida en JSON")

    run = sub.add_parser("run", help="arranca el servidor local y abre la interfaz")
    run.add_argument("--port", type=int, default=0, help="puerto en 127.0.0.1 (0 = uno libre)")
    run.add_argument("--no-browser", action="store_true", help="no abrir el navegador")
    run.add_argument(
        "--ollama-model", default=None, help="modelo de lenguaje local (Ollama en 127.0.0.1)"
    )
    run.add_argument("--ollama-port", type=int, default=11434, help="puerto de Ollama en 127.0.0.1")
    run.add_argument(
        "--models-dir", type=Path, default=None, help="carpeta con modelos locales ya descargados"
    )
    run.add_argument("--ui-dir", type=Path, default=None, help="carpeta de la UI compilada")

    mcp = sub.add_parser(
        "mcp", help="servidor MCP por stdio para agentes (opera sobre un proyecto)"
    )
    mcp.add_argument("--project", type=Path, required=True, help="carpeta del proyecto existente")

    sub.add_parser("version", help="muestra la version")
    return parser


def _configure_output() -> None:
    """Evita errores de codificación en consolas heredadas de Windows."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            reconfigure(encoding="utf-8", errors="replace")


def _run(
    port: int,
    *,
    open_browser: bool,
    ui_dir: Path | None,
    ollama_model: str | None = None,
    ollama_port: int = 11434,
    models_dir: Path | None = None,
) -> int:
    """Arranca el servidor (importación diferida: doctor y version no cargan FastAPI)."""
    from aidivid.media.tools import ToolMissingError, find_tool  # noqa: PLC0415
    from aidivid.server.runtime import serve  # noqa: PLC0415

    for tool in ("ffmpeg", "ffprobe"):
        try:
            find_tool(tool)
        except ToolMissingError as exc:
            print(f"Aviso: {exc} (la importacion de medios no funcionara).", file=sys.stderr)  # noqa: T201
    llm = None
    if ollama_model:
        from aidivid.ai.ollama import OllamaLLM  # noqa: PLC0415

        llm = OllamaLLM(ollama_model, ollama_port)
        if not llm.available():
            msg = "Aviso: el modelo local no responde; el copiloto dara error 503."
            print(msg, file=sys.stderr)  # noqa: T201
    tools = None
    if models_dir is not None:
        from aidivid.ai.toolbox import load_tools  # noqa: PLC0415

        try:
            ffmpeg: str | None = find_tool("ffmpeg")
        except ToolMissingError:
            ffmpeg = None
        tools, notes = load_tools(models_dir, ffmpeg)
        for note in notes:
            print(f"Aviso IA: {note}", file=sys.stderr)  # noqa: T201
    try:
        serve(port, open_browser=open_browser, ui_dir=ui_dir, llm=llm, tools=tools)
    except OSError as exc:
        print(f"No se pudo abrir el puerto: {exc}", file=sys.stderr)  # noqa: T201
        return 1
    except KeyboardInterrupt:
        pass
    return 0


def _mcp(project: Path) -> int:
    from aidivid.mcp.server import McpServer  # noqa: PLC0415
    from aidivid.server.problems import ApiError  # noqa: PLC0415
    from aidivid.server.service import ProjectService  # noqa: PLC0415

    service = ProjectService()
    try:
        service.open(str(project))
    except ApiError as exc:
        print(f"No se pudo abrir el proyecto: {exc.detail or exc.title}", file=sys.stderr)  # noqa: T201
        return 1
    McpServer(service).serve(sys.stdin, sys.stdout)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Punto de entrada. Devuelve el código de salida del proceso."""
    _configure_output()
    args = build_parser().parse_args(argv)
    if args.command == "version":
        print(f"aidivid {__version__}")  # noqa: T201
        return 0
    if args.command == "doctor":
        checks = run_checks()
        print(render_json(checks) if args.json else render_text(checks))  # noqa: T201
        return exit_code(checks)
    if args.command == "mcp":
        return _mcp(args.project)
    if args.command == "run":
        return _run(
            args.port,
            open_browser=not args.no_browser,
            ui_dir=args.ui_dir,
            ollama_model=args.ollama_model,
            ollama_port=args.ollama_port,
            models_dir=args.models_dir,
        )
    return 2  # pragma: no cover - argparse ya exige un subcomando válido
