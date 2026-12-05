"""Proyecto actual del servidor (un único proyecto abierto a la vez)."""

from __future__ import annotations

import threading
from pathlib import Path

from aidivid.core.errors import ProjectError
from aidivid.core.project import MediaRef, Project
from aidivid.media.probe import MediaError, probe_media
from aidivid.media.thumbs import ensure_thumbnail
from aidivid.obs import log_event
from aidivid.server.problems import ApiError
from aidivid.storage import create_project, load_project, save_project


class ProjectService:
    """Mantiene el proyecto abierto; las operaciones son atómicas con un cerrojo."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._folder: Path | None = None
        self._project: Project | None = None

    def _require(self) -> tuple[Path, Project]:
        if self._folder is None or self._project is None:
            raise ApiError(409, "Sin proyecto", "Crea o abre un proyecto primero")
        return self._folder, self._project

    def create(self, folder: str, name: str) -> Project:
        with self._lock:
            try:
                project = create_project(Path(folder), name)
            except (ProjectError, OSError) as exc:
                raise ApiError(422, "No se pudo crear el proyecto", str(exc)) from exc
            self._folder, self._project = Path(folder).resolve(), project
            log_event("project.created", project_id=project.id)
            return project

    def open(self, folder: str) -> Project:
        with self._lock:
            try:
                project = load_project(Path(folder))
            except ProjectError as exc:
                raise ApiError(422, "No se pudo abrir el proyecto", str(exc)) from exc
            self._folder, self._project = Path(folder).resolve(), project
            log_event("project.opened", project_id=project.id, schema=project.schema_version)
            return project

    def save(self) -> None:
        with self._lock:
            folder, project = self._require()
            save_project(folder, project)
            log_event("project.saved", project_id=project.id)

    def list_media(self) -> tuple[MediaRef, ...]:
        with self._lock:
            return self._require()[1].media

    def import_media(self, path: str) -> MediaRef:
        _, project = self._require()
        try:
            ref = probe_media(path)  # fuera del cerrojo: puede tardar
        except MediaError as exc:
            raise ApiError(422, "Medio no válido", str(exc)) from exc
        with self._lock:
            folder, current = self._require()
            if current.id != project.id:
                raise ApiError(
                    409, "Proyecto cambiado", "Se cambió de proyecto durante la importación"
                )
            self._project = current.with_media(ref)
            save_project(folder, self._project)
            log_event("media.imported", media_id=ref.id, kind=ref.kind)
            return ref

    def media(self, media_id: str) -> MediaRef:
        with self._lock:
            found = self._require()[1].find_media(media_id)
        if found is None:
            raise ApiError(404, "No existe", "Medio no encontrado")
        return found

    def thumbnail(self, media_id: str) -> Path:
        ref = self.media(media_id)
        folder = self._require()[0]
        try:
            return ensure_thumbnail(folder / "cache", ref)
        except MediaError as exc:
            raise ApiError(404, "Sin miniatura", str(exc)) from exc
