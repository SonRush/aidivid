"""Migraciones del esquema de `project.json` (política en docs/project-format.md).

Cada versión nueva del esquema añade una función `vN -> vN+1` al registro y una prueba con un
proyecto de ejemplo de la versión anterior. Sin migración probada no se fusiona el cambio.
"""

from __future__ import annotations

import copy
from collections.abc import Callable, Mapping
from typing import Any

from aidivid.core.errors import NewerSchemaError, ProjectError

CURRENT_SCHEMA_VERSION = 1

Migration = Callable[[dict[str, Any]], dict[str, Any]]

# Clave N: migración de la versión N a la N+1. Vacío mientras exista solo la v1.
MIGRATIONS: Mapping[int, Migration] = {}


def migrate(
    data: Mapping[str, Any],
    *,
    current: int = CURRENT_SCHEMA_VERSION,
    migrations: Mapping[int, Migration] = MIGRATIONS,
) -> dict[str, Any]:
    """Devuelve una copia de `data` llevada a la versión `current`.

    No modifica la entrada. Falla con `NewerSchemaError` si el proyecto es más nuevo y con
    `ProjectError` si falta la versión o una migración intermedia.
    """
    version = data.get("schema_version")
    if isinstance(version, bool) or not isinstance(version, int) or version < 1:
        raise ProjectError("schema_version ausente o inválido")
    if version > current:
        raise NewerSchemaError(
            f"el proyecto usa el esquema v{version}; esta versión solo entiende hasta v{current}"
        )
    result = copy.deepcopy(dict(data))
    while version < current:
        step = migrations.get(version)
        if step is None:
            raise ProjectError(f"no hay migración de la v{version} a la v{version + 1}")
        result = step(result)
        version += 1
        result["schema_version"] = version
    return result
