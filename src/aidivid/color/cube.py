"""Validación de LUT 3D en formato `.cube` (texto, tamaño acotado, sin rutas ni directivas)."""

from __future__ import annotations

import math
import re

from aidivid.core.errors import AIDividError

MAX_BYTES = 8 * 1024 * 1024
MAX_SIZE = 65
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _.-]{0,80}\.cube$")


class LutError(AIDividError):
    """LUT no válida."""


def _size(line: str) -> int:
    parts = line.split()
    if len(parts) != 2 or not parts[1].isdigit() or not 2 <= int(parts[1]) <= MAX_SIZE:
        raise LutError(f"LUT_3D_SIZE debe estar entre 2 y {MAX_SIZE}")
    return int(parts[1])


def _check_row(line: str) -> None:
    values = line.split()
    if len(values) != 3:
        raise LutError("línea de datos no válida en la LUT")
    try:
        numbers = [float(v) for v in values]
    except ValueError as exc:
        raise LutError("valor no numérico en la LUT") from exc
    if not all(math.isfinite(n) for n in numbers):
        raise LutError("valor no finito en la LUT")


def validate_cube(data: bytes) -> int:
    """Comprueba un `.cube` 3D y devuelve su tamaño de lado."""
    if len(data) > MAX_BYTES:
        raise LutError("la LUT es demasiado grande")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise LutError("la LUT debe ser texto UTF-8") from exc
    size = rows = 0
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        head = line.split()[0]
        if head == "LUT_3D_SIZE":
            size = _size(line)
        elif head == "LUT_1D_SIZE":
            raise LutError("solo se admiten LUT 3D")
        elif head not in ("TITLE", "DOMAIN_MIN", "DOMAIN_MAX"):
            _check_row(line)
            rows += 1
    if size == 0:
        raise LutError("falta LUT_3D_SIZE")
    if rows != size**3:
        raise LutError(f"se esperaban {size**3} filas y hay {rows}")
    return size
