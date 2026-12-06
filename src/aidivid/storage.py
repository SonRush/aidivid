"""Lectura y escritura del proyecto en disco (carpeta con `project.json`)."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from aidivid.core.errors import ProjectError
from aidivid.core.project import Project, project_from_dict

PROJECT_FILE = "project.json"
MAX_PROJECT_BYTES = 16 * 1024 * 1024


def create_project(folder: Path, name: str, frame_rate: tuple[int, int] = (30, 1)) -> Project:
    """Crea un proyecto nuevo en `folder` (que no debe contener ya un proyecto)."""
    folder = folder.resolve()
    if (folder / PROJECT_FILE).exists():
        raise ProjectError("la carpeta ya contiene un proyecto")
    folder.mkdir(parents=True, exist_ok=True)
    project = Project.new(name, frame_rate)
    save_project(folder, project)
    return project


def load_project(folder: Path) -> Project:
    """Abre el proyecto de `folder`, migrando el esquema en memoria si es antiguo."""
    path = folder.resolve() / PROJECT_FILE
    if not path.is_file():
        raise ProjectError("la carpeta no contiene un proyecto de AIDivid")
    if path.stat().st_size > MAX_PROJECT_BYTES:
        raise ProjectError("project.json es demasiado grande")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ProjectError("project.json no se puede leer como JSON") from exc
    if not isinstance(data, dict):
        raise ProjectError("project.json debe ser un objeto")
    return project_from_dict(data)


def save_project(folder: Path, project: Project) -> None:
    """Guarda de forma atómica: archivo temporal en la misma carpeta y reemplazo."""
    folder = folder.resolve()
    text = json.dumps(project.to_dict(), ensure_ascii=False, indent=2) + "\n"
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=".project-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        Path(tmp).replace(folder / PROJECT_FILE)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


TIMELINE_FILE = "project.otio"
JOURNAL_DIR = "journal"
JOURNAL_FILE = "commands.jsonl"


def _atomic_write(path: Path, text: str) -> None:
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-", suffix=".part")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        Path(tmp).replace(path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def read_timeline_text(folder: Path) -> str | None:
    """Contenido de `project.otio` o `None` si todavía no existe."""
    path = folder.resolve() / TIMELINE_FILE
    if not path.is_file():
        return None
    if path.stat().st_size > MAX_PROJECT_BYTES * 8:
        raise ProjectError("project.otio es demasiado grande")
    return path.read_text(encoding="utf-8")


def write_timeline_text(folder: Path, text: str) -> None:
    _atomic_write(folder.resolve() / TIMELINE_FILE, text)


def journal_path(folder: Path) -> Path:
    return folder.resolve() / JOURNAL_DIR / JOURNAL_FILE


def append_journal(folder: Path, line: str) -> None:
    """Añade una línea al diario y la fuerza a disco (recuperación ante caída, NF-05)."""
    path = journal_path(folder)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(line + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def read_journal(folder: Path) -> list[str]:
    path = journal_path(folder)
    if not path.is_file():
        return []
    return [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]


def clear_journal(folder: Path) -> None:
    journal_path(folder).unlink(missing_ok=True)
