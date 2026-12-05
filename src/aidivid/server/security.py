"""Seguridad del servidor local (NF-01; amenazas T-01…T-04).

* Escucha solo en 127.0.0.1 (lo garantiza `runtime.serve`).
* `Host` debe ser de bucle local (defensa contra *DNS rebinding*).
* Si hay `Origin`, debe ser exactamente el propio servidor (sin CORS permisivo).
* Toda ruta salvo `/health` exige el token efímero (cabecera `Authorization: Bearer`) o, solo
  para las lecturas de medios, la cookie de sesión derivada del token.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request, Response

from aidivid.server.problems import ApiError, problem

LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "[::1]"})
COOKIE_NAME = "aidivid_session"
PUBLIC_PATHS = frozenset({"/health"})

CSP = (
    "default-src 'self'; img-src 'self' data:; media-src 'self'; connect-src 'self'; "
    "frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
)


def new_token() -> str:
    """Token aleatorio de 256 bits; se genera en cada arranque y no se guarda en disco."""
    return secrets.token_urlsafe(32)


@dataclass(frozen=True)
class Credentials:
    """Token del arranque y su cookie derivada."""

    token: str

    @property
    def cookie(self) -> str:
        return hmac.new(self.token.encode(), b"aidivid-session", hashlib.sha256).hexdigest()

    def accepts_bearer(self, header: str | None) -> bool:
        if not header or not header.startswith("Bearer "):
            return False
        return hmac.compare_digest(header.removeprefix("Bearer ").strip(), self.token)

    def accepts_cookie(self, value: str | None) -> bool:
        return bool(value) and hmac.compare_digest(value or "", self.cookie)


def _host_name(host_header: str) -> str:
    if host_header.startswith("["):
        return host_header.split("]", maxsplit=1)[0] + "]"
    return host_header.rsplit(":", 1)[0] if ":" in host_header else host_header


def check_host_and_origin(request: Request) -> None:
    """Rechaza `Host` ajeno y `Origin` de otro sitio."""
    host = request.headers.get("host", "")
    if _host_name(host).lower() not in LOOPBACK_HOSTS:
        raise ApiError(401, "No autorizado", "Host no permitido")
    origin = request.headers.get("origin")
    if origin is not None and origin != f"http://{host}":
        raise ApiError(401, "No autorizado", "Origin no permitido")


async def security_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Aplica Host/Origin a todo y añade cabeceras de seguridad a las respuestas."""
    try:
        check_host_and_origin(request)
    except ApiError as exc:
        return problem(exc.status, exc.title, exc.detail)
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = CSP
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-store"
    return response


def _credentials(request: Request) -> Credentials:
    creds: Credentials = request.app.state.credentials
    return creds


def require_bearer(request: Request) -> None:
    """Dependencia: exige `Authorization: Bearer <token>`."""
    if not _credentials(request).accepts_bearer(request.headers.get("authorization")):
        raise ApiError(401, "No autorizado", "Falta el token o es inválido")


def require_bearer_or_cookie(request: Request) -> None:
    """Dependencia para lecturas de medios: bearer o cookie de sesión."""
    creds = _credentials(request)
    if creds.accepts_bearer(request.headers.get("authorization")):
        return
    if creds.accepts_cookie(request.cookies.get(COOKIE_NAME)):
        return
    raise ApiError(401, "No autorizado", "Falta el token o es inválido")


Authed = Annotated[None, Depends(require_bearer)]
AuthedMedia = Annotated[None, Depends(require_bearer_or_cookie)]
