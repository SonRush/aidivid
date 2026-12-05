"""Adaptador de Ollama contra un servidor falso en 127.0.0.1."""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from aidivid.ai.ollama import OllamaLLM
from aidivid.ai.providers import AIUnavailableError

THINK_REPLY = "<think>" + chr(10) + "hmm" + chr(10) + "</think>" + '{"ok": 1}'


class _Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, obj: object) -> None:
        raw = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        self._send(200, {"models": [{"name": "qwen:latest"}]})

    def do_POST(self) -> None:
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if body["model"] == "roto":
            self._send(500, {})
        elif body["model"] == "raro":
            self._send(200, {"otra": 1})
        elif body["model"] == "piensa":
            self._send(200, {"message": {"content": THINK_REPLY}})
        else:
            self._send(200, {"message": {"content": "hola " + body["messages"][1]["content"]}})

    def log_message(self, *_args: object) -> None:
        return


@pytest.fixture
def port() -> Iterator[int]:
    server = HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield int(server.server_address[1])
    server.shutdown()
    server.server_close()


def test_complete_and_available(port: int) -> None:
    llm = OllamaLLM("qwen", port)
    assert llm.available()
    assert llm.complete("sistema", "mundo") == "hola mundo"
    assert not OllamaLLM("otro", port).available()


def test_errors_are_domain_errors(port: int) -> None:
    with pytest.raises(AIUnavailableError, match="500"):
        OllamaLLM("roto", port).complete("s", "u")
    with pytest.raises(AIUnavailableError, match="inesperada"):
        OllamaLLM("raro", port).complete("s", "u")


def test_refuses_non_loopback_and_dead_port() -> None:
    with pytest.raises(AIUnavailableError, match="este equipo"):
        OllamaLLM("m", 11434, host="192.168.1.5")
    with pytest.raises(AIUnavailableError):
        OllamaLLM("", 11434)
    dead = OllamaLLM("m", 9, timeout=2)
    assert not dead.available()
    with pytest.raises(AIUnavailableError, match="contactar"):
        dead.complete("s", "u")


def test_thinking_block_is_removed(port: int) -> None:
    assert OllamaLLM("piensa", port).complete("s", "u") == '{"ok": 1}'
