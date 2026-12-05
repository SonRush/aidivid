"""Diagnóstico local de AIDivid.

Garantías (requisitos C-04, NF-04 y amenaza T-11):

* No realiza ninguna llamada de red.
* No imprime rutas de usuario ni nombres de equipo/usuario.
* Solo ejecuta herramientas externas conocidas (`ffmpeg`, `ffprobe`, `nvidia-smi`) con una lista
  de argumentos fija, sin shell y con tiempo máximo.
"""

from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess  # nosec B404 - solo para sondear versiones de herramientas conocidas
import sys
from collections.abc import Callable
from dataclasses import asdict, dataclass
from enum import StrEnum
from pathlib import Path

MIN_PYTHON: tuple[int, int] = (3, 12)
MIN_FREE_GB: float = 5.0
TOOL_TIMEOUT_S: float = 10.0

Which = Callable[[str], str | None]
Runner = Callable[[list[str]], str | None]


class Status(StrEnum):
    """Resultado de un chequeo."""

    OK = "ok"
    WARN = "warn"
    FAIL = "fail"


@dataclass(frozen=True)
class Check:
    """Un chequeo del diagnóstico."""

    id: str
    title: str
    status: Status
    detail: str
    remedy: str | None = None


def run_tool(args: list[str]) -> str | None:
    """Ejecuta una herramienta y devuelve su salida estándar, o `None` si falla."""
    try:
        done = subprocess.run(  # noqa: S603  # nosec B603 - lista fija, sin shell, con tiempo máximo
            args,
            capture_output=True,
            text=True,
            timeout=TOOL_TIMEOUT_S,
            check=False,
            stdin=subprocess.DEVNULL,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    return done.stdout


def check_python(version: tuple[int, int, int] | None = None) -> Check:
    """Comprueba la versión de Python."""
    ver = version or (sys.version_info.major, sys.version_info.minor, sys.version_info.micro)
    text = ".".join(str(part) for part in ver)
    if ver[:2] >= MIN_PYTHON:
        return Check("python", "Python", Status.OK, f"Python {text}")
    return Check(
        "python",
        "Python",
        Status.FAIL,
        f"Python {text}; se necesita {MIN_PYTHON[0]}.{MIN_PYTHON[1]} o superior",
        "Instala Python 3.12+ o define AIDIVID_ALLOW_PYTHON_DOWNLOAD=1 para que uv lo descargue.",
    )


def check_platform(system: str | None = None, machine: str | None = None) -> Check:
    """Comprueba el sistema operativo soportado (Windows primero, ver D-3)."""
    name = system or platform.system()
    arch = machine or platform.machine()
    if name == "Windows":
        return Check("platform", "Sistema operativo", Status.OK, f"Windows {arch}")
    if name == "Linux":
        return Check(
            "platform", "Sistema operativo", Status.WARN, f"Linux {arch} (soporte previsto en 1.1)"
        )
    return Check("platform", "Sistema operativo", Status.WARN, f"{name} {arch} (sin probar)")


def _parse_ffmpeg_version(output: str) -> str | None:
    match = re.search(r"^(?:ffmpeg|ffprobe) version (\S+)", output, flags=re.MULTILINE)
    return match.group(1) if match else None


def check_ffmpeg(
    which: Which = shutil.which,
    runner: Runner = run_tool,
    environ: dict[str, str] | None = None,
    tool: str = "ffmpeg",
) -> Check:
    """Comprueba que `ffmpeg` o `ffprobe` estén disponibles.

    Variable opcional `AIDIVID_FFMPEG` / `AIDIVID_FFPROBE` con la ruta al ejecutable.
    """
    env = os.environ if environ is None else environ
    override = env.get(f"AIDIVID_{tool.upper()}")
    exe = override or which(tool)
    remedy = (
        f"Instala {tool} (FFmpeg) y añádelo al PATH, o define AIDIVID_{tool.upper()}. "
        "El gestor de artefactos con verificación SHA-256 llegará en la Fase 5."
    )
    if not exe:
        return Check(tool, tool, Status.WARN, "no encontrado (opcional en la Fase 0)", remedy)
    out = runner([exe, "-version"])
    version = _parse_ffmpeg_version(out) if out else None
    if version is None:
        return Check(tool, tool, Status.WARN, "encontrado, pero no se pudo leer la versión", remedy)
    return Check(tool, tool, Status.OK, f"{tool} {version}")


def check_h264_encoder(encoders: frozenset[str] | None = None) -> Check:
    """Indica si ffmpeg puede codificar H.264 (las compilaciones LGPL no traen libx264)."""
    if encoders is None:
        try:
            from aidivid.render.profiles import available_encoders  # noqa: PLC0415

            encoders = available_encoders()
        except Exception:  # sin ffmpeg o salida inesperada: ya lo avisan los chequeos de ffmpeg
            return Check("h264", "Codificador H.264", Status.WARN, "no se pudo determinar")
    order = ("libx264", "h264_nvenc", "h264_qsv", "h264_amf", "h264_mf")
    found = [name for name in order if name in encoders]
    if found:
        return Check("h264", "Codificador H.264", Status.OK, ", ".join(found))
    return Check(
        "h264",
        "Codificador H.264",
        Status.WARN,
        "ninguno disponible",
        "Usa WebM/VP9 o un FFmpeg con libx264 o con aceleración por hardware.",
    )


def check_disk(path: Path | None = None, min_gb: float = MIN_FREE_GB) -> Check:
    """Comprueba el espacio libre en el disco de trabajo (sin imprimir la ruta)."""
    target = path or Path.cwd()
    try:
        free_gb = shutil.disk_usage(target).free / 1024**3
    except OSError:
        return Check("disk", "Espacio en disco", Status.WARN, "no se pudo medir")
    if free_gb >= min_gb:
        return Check("disk", "Espacio en disco", Status.OK, f"{free_gb:.1f} GB libres")
    return Check(
        "disk",
        "Espacio en disco",
        Status.WARN,
        f"{free_gb:.1f} GB libres; se recomiendan al menos {min_gb:.0f} GB",
        "Libera espacio o usa otra unidad para proyectos y modelos.",
    )


def check_gpu(which: Which = shutil.which, runner: Runner = run_tool) -> Check:
    """Detecta una GPU NVIDIA (opcional; sin ella la IA usará CPU)."""
    exe = which("nvidia-smi")
    cpu_only = "No se detectó GPU NVIDIA; la IA usará CPU (más lenta)."
    if not exe:
        return Check("gpu", "GPU", Status.WARN, cpu_only)
    out = runner([exe, "--query-gpu=name,memory.total", "--format=csv,noheader"])
    if not out or not out.strip():
        return Check("gpu", "GPU", Status.WARN, cpu_only)
    return Check("gpu", "GPU", Status.OK, out.strip().splitlines()[0])


def check_uv(which: Which = shutil.which) -> Check:
    """Comprueba que `uv` esté disponible (lo usan los lanzadores)."""
    if which("uv"):
        return Check("uv", "uv", Status.OK, "disponible")
    return Check(
        "uv",
        "uv",
        Status.WARN,
        "no está en el PATH",
        "Instala uv desde https://docs.astral.sh/uv/ para usar los lanzadores.",
    )


def check_network_policy() -> Check:
    """Declara la política de red (informativo)."""
    return Check(
        "network",
        "Política de red",
        Status.OK,
        "Este comando no realiza llamadas de red; sin telemetría ni cuentas.",
    )


def run_checks() -> list[Check]:
    """Ejecuta todos los chequeos en orden."""
    return [
        check_python(),
        check_platform(),
        check_uv(),
        check_ffmpeg(tool="ffmpeg"),
        check_ffmpeg(tool="ffprobe"),
        check_h264_encoder(),
        check_gpu(),
        check_disk(),
        check_network_policy(),
    ]


_MARK = {Status.OK: "[OK]  ", Status.WARN: "[AVISO]", Status.FAIL: "[FALLO]"}


def render_text(checks: list[Check]) -> str:
    """Formatea el diagnóstico para la consola."""
    lines = ["AIDivid - diagnostico local", ""]
    for check in checks:
        lines.append(f"{_MARK[check.status]} {check.title}: {check.detail}")
        if check.remedy and check.status is not Status.OK:
            lines.append(f"         -> {check.remedy}")
    failed = sum(c.status is Status.FAIL for c in checks)
    warned = sum(c.status is Status.WARN for c in checks)
    lines += ["", f"Resumen: {failed} fallo(s), {warned} aviso(s)."]
    return "\n".join(lines)


def render_json(checks: list[Check]) -> str:
    """Formatea el diagnóstico como JSON (sin rutas de usuario)."""
    payload = {
        "ok": exit_code(checks) == 0,
        "checks": [{**asdict(c), "status": c.status.value} for c in checks],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def exit_code(checks: list[Check]) -> int:
    """`1` si algún chequeo crítico falla; `0` en otro caso."""
    return 1 if any(c.status is Status.FAIL for c in checks) else 0
