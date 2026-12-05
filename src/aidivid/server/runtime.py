"""Arranque del servidor: solo `127.0.0.1`, puerto libre y token efímero."""

from __future__ import annotations

import socket
import threading
import webbrowser
from pathlib import Path

import uvicorn

from aidivid.ai.providers import LLM
from aidivid.ai.toolbox import AITools
from aidivid.obs import default_log_dir, log_event, setup_logging
from aidivid.server.app import create_app
from aidivid.server.security import new_token

HOST = "127.0.0.1"


def default_ui_dir() -> Path:
    """UI compilada (`apps/ui/dist`) si existe junto al código fuente."""
    return Path(__file__).resolve().parents[3] / "apps" / "ui" / "dist"


def bind_local_socket(port: int = 0) -> socket.socket:
    """Abre un socket de escucha en 127.0.0.1 (puerto 0 = uno libre)."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((HOST, port))
    sock.listen(64)
    return sock


def serve(
    port: int = 0,
    *,
    open_browser: bool = True,
    ui_dir: Path | None = None,
    llm: LLM | None = None,
    tools: AITools | None = None,
) -> None:
    """Arranca el servidor y bloquea hasta que se detiene (Ctrl+C)."""
    setup_logging(default_log_dir())
    token = new_token()
    app = create_app(token, ui_dir or default_ui_dir(), llm=llm, tools=tools)
    sock = bind_local_socket(port)
    actual_port = sock.getsockname()[1]
    # El token va en el fragmento (#): el navegador no lo envía al servidor ni queda en registros.
    url = f"http://{HOST}:{actual_port}/#token={token}"
    log_event("server.started", port=actual_port)
    print(f"AIDivid listo: {url}", flush=True)  # noqa: T201
    print("Pulsa Ctrl+C para detenerlo.", flush=True)  # noqa: T201
    if open_browser:
        threading.Timer(0.8, webbrowser.open, args=(url,)).start()
    config = uvicorn.Config(app, log_config=None, access_log=False, server_header=False)
    uvicorn.Server(config).run(sockets=[sock])
    log_event("server.stopped")
