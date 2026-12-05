"""NF-01 y amenazas T-01…T-04: token, Host y Origin."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from aidivid.server.app import create_app

TOKEN = "t" * 43
BASE = "http://127.0.0.1:8000"
PROTECTED = [
    ("POST", "/v1/session"),
    ("POST", "/v1/projects"),
    ("POST", "/v1/projects/open"),
    ("POST", "/v1/projects/current/save"),
    ("GET", "/v1/media"),
    ("POST", "/v1/media"),
    ("GET", "/v1/media/x/thumbnail"),
    ("GET", "/v1/media/x/stream"),
    ("GET", "/v1/media/x/waveform"),
    ("GET", "/v1/timeline"),
    ("POST", "/v1/commands"),
    ("POST", "/v1/commands/transaction"),
    ("POST", "/v1/undo"),
    ("POST", "/v1/redo"),
    ("GET", "/v1/export-profiles"),
    ("GET", "/v1/exports"),
    ("POST", "/v1/exports"),
    ("GET", "/v1/exports/x"),
    ("DELETE", "/v1/exports/x"),
]


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app(TOKEN), base_url=BASE)


def _bearer(token: str = TOKEN) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_health_is_public_and_minimal(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert set(response.json()) == {"status", "version"}


@pytest.mark.parametrize(("method", "path"), PROTECTED)
def test_protected_routes_require_token(client: TestClient, method: str, path: str) -> None:
    for headers in ({}, _bearer("incorrecto"), {"Authorization": TOKEN}):
        response = client.request(method, path, headers=headers)
        assert response.status_code == 401, (method, path, headers)
        assert response.headers["content-type"].startswith("application/problem+json")


@pytest.mark.parametrize("host", ["evil.example", "127.0.0.1.evil.example", "192.168.1.5:8000"])
def test_foreign_host_rejected_even_with_token(client: TestClient, host: str) -> None:
    assert client.get("/health", headers={"Host": host}).status_code == 401
    assert client.get("/v1/media", headers={**_bearer(), "Host": host}).status_code == 401


@pytest.mark.parametrize("host", ["127.0.0.1:8000", "localhost:8000", "[::1]:8000"])
def test_loopback_hosts_accepted(client: TestClient, host: str) -> None:
    assert client.get("/health", headers={"Host": host}).status_code == 200


@pytest.mark.parametrize("origin", ["https://evil.example", "http://localhost:9999", "null"])
def test_foreign_origin_rejected_even_with_token(client: TestClient, origin: str) -> None:
    response = client.post("/v1/session", headers={**_bearer(), "Origin": origin})
    assert response.status_code == 401
    assert "access-control-allow-origin" not in response.headers


def test_same_origin_accepted(client: TestClient) -> None:
    response = client.post("/v1/session", headers={**_bearer(), "Origin": BASE})
    assert response.status_code == 204


def test_session_cookie_is_httponly_strict_and_not_the_token(client: TestClient) -> None:
    response = client.post("/v1/session", headers=_bearer())
    cookie = response.headers["set-cookie"]
    assert "HttpOnly" in cookie
    assert "SameSite=strict" in cookie or "samesite=strict" in cookie.lower()
    assert TOKEN not in cookie


def test_cookie_cannot_mutate_state(client: TestClient) -> None:
    client.post("/v1/session", headers=_bearer())  # el cliente guarda la cookie
    assert client.post("/v1/projects/current/save").status_code == 401
    assert client.post("/v1/projects", json={"folder": "x", "name": "y"}).status_code == 401
    assert client.get("/v1/media").status_code == 401


def test_security_headers_present(client: TestClient) -> None:
    headers = client.get("/health").headers
    assert "default-src 'self'" in headers["content-security-policy"]
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["cache-control"] == "no-store"


def test_no_cors_and_no_docs(client: TestClient) -> None:
    preflight = client.options(
        "/v1/media",
        headers={
            "Origin": "https://evil.example",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert "access-control-allow-origin" not in preflight.headers
    assert client.get("/docs").status_code == 404
    assert client.get("/openapi.json").status_code == 404


def test_tokens_are_unique_and_long() -> None:
    from aidivid.server.security import new_token  # noqa: PLC0415

    tokens = {new_token() for _ in range(50)}
    assert len(tokens) == 50
    assert all(len(t) >= 43 for t in tokens)
