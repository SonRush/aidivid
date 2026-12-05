"""Pruebas de política: hacen cumplir los requisitos C-01…C-04 y NF-04 sobre el propio código.

Si una de estas pruebas falla, el cambio contradice un principio del proyecto. No se "arregla"
añadiendo una excepción sin un ADR que lo justifique.
"""

from __future__ import annotations

import ast
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src" / "aidivid"

# C-01 / C-02 / NF-04: nada de licencias, pagos, cuentas, HWID, marca de agua ni telemetría.
FORBIDDEN_TERMS = (
    "lemonsqueezy",
    "stripe",
    "license_key",
    "licensekey",
    "machine_id",
    "hwid",
    "telemetry",
    "analytics",
    "sendbeacon",
    "workers.dev",
    "sentry",
    "mixpanel",
    "posthog",
    "watermark",
    "subscription",
    "checkout",
)

# C-04: bibliotecas de red prohibidas fuera de los módulos con permiso explícito.
NETWORK_MODULES = frozenset(
    {
        "socket",
        "ssl",
        "http.client",
        "http.server",
        "urllib.request",
        "ftplib",
        "smtplib",
        "telnetlib",
        "xmlrpc.client",
        "requests",
        "httpx",
        "aiohttp",
        "urllib3",
        "websockets",
        "websocket",
    }
)
# Rutas (relativas a src/aidivid) con permiso de red documentado en un ADR.
NETWORK_ALLOWLIST: tuple[str, ...] = ("server/", "ai/artifacts.py", "ai/ollama.py")

BINARY_SUFFIXES = frozenset(
    {".exe", ".dll", ".msi", ".so", ".dylib", ".pyd", ".bin", ".whl", ".dmg", ".appimage", ".deb"}
)


def _python_sources() -> list[Path]:
    return sorted(SRC.rglob("*.py"))


def test_no_forbidden_terms() -> None:
    offenders: list[str] = []
    for path in _python_sources():
        text = path.read_text(encoding="utf-8").lower()
        offenders += [f"{path.relative_to(ROOT)}: {t}" for t in FORBIDDEN_TERMS if t in text]
    assert not offenders, "términos prohibidos en el código:\n" + "\n".join(offenders)


def _imported_modules(tree: ast.AST) -> set[str]:
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module)
            found.update(f"{node.module}.{alias.name}" for alias in node.names)
    return found


def _is_network(module: str) -> bool:
    return any(module == m or module.startswith(f"{m}.") for m in NETWORK_MODULES)


def test_no_network_imports() -> None:
    offenders: list[str] = []
    for path in _python_sources():
        rel = path.relative_to(SRC).as_posix()
        if rel.startswith(NETWORK_ALLOWLIST):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        offenders += [f"{rel}: {m}" for m in sorted(_imported_modules(tree)) if _is_network(m)]
    assert not offenders, "importaciones de red no permitidas:\n" + "\n".join(offenders)


def test_detector_de_red_funciona() -> None:
    """Meta-prueba: el detector realmente detecta importaciones de red."""
    tree = ast.parse(
        "import socket\nfrom urllib import request\nfrom urllib.request import urlopen"
    )
    modules = _imported_modules(tree)
    assert {m for m in modules if _is_network(m)} >= {"socket", "urllib.request"}


def _git_files() -> list[Path]:
    git = shutil.which("git")
    if git is None or not (ROOT / ".git").exists():
        pytest.skip("no es un repositorio git")
    done = subprocess.run(
        [git, "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
        cwd=ROOT,
        capture_output=True,
        check=True,
    )
    return [ROOT / p for p in done.stdout.decode("utf-8").split("\0") if p]


def test_no_binaries_tracked() -> None:
    offenders: list[str] = []
    for path in _git_files():
        if not path.is_file():
            continue
        if path.suffix.lower() in BINARY_SUFFIXES:
            offenders.append(path.relative_to(ROOT).as_posix())
            continue
        with path.open("rb") as handle:
            head = handle.read(4)
        if head[:2] == b"MZ" or head == b"\x7fELF":
            offenders.append(path.relative_to(ROOT).as_posix())
    assert not offenders, "binarios ejecutables en el repositorio:\n" + "\n".join(offenders)


# F-24: la captura nunca instala *hooks* globales de teclado/ratón ni registra pulsaciones.
INPUT_HOOK_TERMS = (
    "pynput",
    "SetWindowsHookEx",
    "GetAsyncKeyState",
    "GetKeyboardState",
    "win32api",
)


def test_no_global_input_hooks() -> None:
    offenders = [
        f"{p.relative_to(ROOT)}: {term}"
        for p in _python_sources()
        for term in INPUT_HOOK_TERMS
        if term in p.read_text(encoding="utf-8")
    ]
    assert not offenders, "hooks de entrada globales:\n" + "\n".join(offenders)
