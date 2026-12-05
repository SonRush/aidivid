"""Errores del módulo de render."""

from __future__ import annotations

from aidivid.core.errors import AIDividError


class RenderError(AIDividError):
    """No se puede construir o ejecutar el render."""
