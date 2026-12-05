"""Arranque real: solo bucle local y modo sin red."""

from __future__ import annotations

import socket
import threading
import time

import httpx
import pytest
import uvicorn

from aidivid.server.app import create_app
from aidivid.server.runtime import bind_local_socket
from tests.conftest import OutboundNetworkError

TOKEN = "t" * 43


def test_socket_binds_loopback_only() -> None:
    sock = bind_local_socket(0)
    try:
        host, port = sock.getsockname()
        assert host == "127.0.0.1"
        assert port > 0
    finally:
        sock.close()


def test_outbound_network_is_blocked_by_fixture() -> None:
    with socket.socket() as sock, pytest.raises(OutboundNetworkError):
        sock.connect(("8.8.8.8", 53))


def test_real_server_works_without_network() -> None:
    sock = bind_local_socket(0)
    port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(create_app(TOKEN), log_config=None, access_log=False))
    thread = threading.Thread(target=lambda: server.run(sockets=[sock]), daemon=True)
    thread.start()
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.05)
        assert server.started
        base = f"http://127.0.0.1:{port}"
        assert httpx.get(f"{base}/health").status_code == 200
        assert httpx.get(f"{base}/v1/media").status_code == 401
        evil = httpx.get(f"{base}/health", headers={"Host": "evil.example"})
        assert evil.status_code == 401
    finally:
        server.should_exit = True
        thread.join(timeout=5)
        sock.close()
