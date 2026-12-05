"""Errores del dominio (sin E/S)."""

from __future__ import annotations


class AIDividError(Exception):
    """Base de los errores previstos del dominio."""


class ProjectError(AIDividError):
    """El proyecto es inválido o no se puede abrir."""


class NewerSchemaError(ProjectError):
    """El proyecto fue guardado con una versión de esquema más nueva que la soportada."""
