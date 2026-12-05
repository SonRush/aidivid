"""Interfaz de línea de comandos de AIDivid."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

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

    sub.add_parser("version", help="muestra la version")
    return parser


def _configure_output() -> None:
    """Evita errores de codificación en consolas heredadas de Windows."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            reconfigure(encoding="utf-8", errors="replace")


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
    return 2  # pragma: no cover - argparse ya exige un subcomando válido
