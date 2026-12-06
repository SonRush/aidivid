"""Proyecto actual del servidor (un único proyecto abierto a la vez)."""

from __future__ import annotations

import json
import re
import threading
from collections.abc import Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from aidivid.ai.proposals import Proposal, apply_proposal
from aidivid.color.cube import NAME_RE, LutError, validate_cube
from aidivid.core.commands import Command, CommandStack, command_from_dict
from aidivid.core.errors import AIDividError, ProjectError
from aidivid.core.project import MediaRef, Project
from aidivid.core.timeline import EditError, Timeline
from aidivid.interchange.otio import otio_to_timeline, timeline_to_otio
from aidivid.media.probe import MediaError, probe_media
from aidivid.media.thumbs import ensure_thumbnail
from aidivid.media.waveform import ensure_waveform
from aidivid.obs import log_event
from aidivid.render.errors import RenderError
from aidivid.render.plan import RenderPlan, build_plan
from aidivid.render.proxy import ensure_proxy, needs_proxy, proxy_path
from aidivid.render.scopes import render_scope
from aidivid.server.problems import ApiError
from aidivid.storage import (
    append_journal,
    clear_journal,
    create_project,
    load_project,
    read_journal,
    read_timeline_text,
    save_project,
    write_timeline_text,
)

UPLOAD_NAME_RE = re.compile(r"^[\w .()\-]{1,120}$")


@dataclass(frozen=True)
class Opened:
    project: Project
    recovered_commands: int = 0


class ProjectService:
    """Mantiene el proyecto abierto; las operaciones son atómicas con un cerrojo."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._folder: Path | None = None
        self._project: Project | None = None
        self._stack = CommandStack()
        self._proxying: set[str] = set()

    def _require(self) -> tuple[Path, Project]:
        if self._folder is None or self._project is None:
            raise ApiError(409, "Sin proyecto", "Crea o abre un proyecto primero")
        return self._folder, self._project

    # ------------------------------------------------------------------ proyecto
    def create(self, folder: str, name: str, frame_rate: tuple[int, int] = (30, 1)) -> Opened:
        with self._lock:
            try:
                project = create_project(Path(folder), name, frame_rate)
                resolved = Path(folder).resolve()
                stack = CommandStack(Timeline(fps=project.settings.frame_rate))
                write_timeline_text(resolved, timeline_to_otio(stack.timeline, project.name))
            except (ProjectError, OSError) as exc:
                raise ApiError(422, "No se pudo crear el proyecto", str(exc)) from exc
            self._folder, self._project, self._stack = resolved, project, stack
            log_event("project.created", project_id=project.id)
            return Opened(project)

    def open(self, folder: str) -> Opened:
        with self._lock:
            try:
                project = load_project(Path(folder))
                resolved = Path(folder).resolve()
                text = read_timeline_text(resolved)
                base = otio_to_timeline(text) if text else Timeline(fps=project.settings.frame_rate)
                stack, recovered = self._replay(CommandStack(base), read_journal(resolved))
            except (ProjectError, EditError, OSError) as exc:
                raise ApiError(422, "No se pudo abrir el proyecto", str(exc)) from exc
            self._folder, self._project, self._stack = resolved, project, stack
            log_event("project.opened", project_id=project.id, recovered=recovered)
            return Opened(project, recovered)

    @staticmethod
    def _replay(stack: CommandStack, lines: list[str]) -> tuple[CommandStack, int]:
        """Reaplica el diario de comandos (recuperación tras una caída)."""
        count = 0
        for line in lines:
            try:
                entry = json.loads(line)
            except ValueError:
                break  # línea truncada por la caída: se ignora lo que sigue
            try:
                if entry.get("undo"):
                    stack.undo()
                elif entry.get("redo"):
                    stack.redo()
                elif "transaction" in entry:
                    stack.execute_transaction([command_from_dict(c) for c in entry["transaction"]])
                else:
                    stack.execute(command_from_dict(entry["cmd"]))
            except (EditError, KeyError, AttributeError):
                break
            count += 1
        return stack, count

    def save(self) -> None:
        with self._lock:
            folder, project = self._require()
            save_project(folder, project)
            write_timeline_text(folder, timeline_to_otio(self._stack.timeline, project.name))
            clear_journal(folder)  # lo guardado ya contiene todo lo del diario
            log_event("project.saved", project_id=project.id)

    # ----------------------------------------------------------------- timeline
    def timeline(self) -> tuple[Timeline, bool, bool]:
        with self._lock:
            self._require()
            return self._stack.timeline, self._stack.can_undo, self._stack.can_redo

    def _journal(self, entry: Mapping[str, Any]) -> None:
        folder = self._require()[0]
        append_journal(folder, json.dumps(entry, ensure_ascii=False, separators=(",", ":")))

    def execute(self, data: Mapping[str, Any]) -> None:
        with self._lock:
            self._require()
            try:
                command = command_from_dict(data)
                self._check_media(command)
                self._stack.execute(command)
            except AIDividError as exc:
                raise ApiError(422, "Edición no válida", str(exc)) from exc
            self._journal({"cmd": command.to_dict()})

    def transaction(self, items: list[Mapping[str, Any]]) -> None:
        with self._lock:
            self._require()
            try:
                commands = [command_from_dict(i) for i in items]
                for command in commands:
                    self._check_media(command)
                self._stack.execute_transaction(commands)
            except AIDividError as exc:
                raise ApiError(422, "Edición no válida", str(exc)) from exc
            self._journal({"transaction": [c.to_dict() for c in commands]})

    def apply_proposal(self, proposal: Proposal) -> None:
        """Aplica una propuesta de IA revisada como una sola transacción deshacible."""
        with self._lock:
            self._require()
            try:
                apply_proposal(self._stack, proposal)
            except AIDividError as exc:
                raise ApiError(409, "Propuesta no aplicable", str(exc)) from exc
            self._journal({"transaction": [c.to_dict() for c in proposal.commands]})
            log_event("ai.proposal.applied", kind=proposal.kind, commands=len(proposal.commands))

    def _check_media(self, command: Command) -> None:
        if command.op == "insert_clip":
            media_id = command.args.get("media_id")
            if not isinstance(media_id, str) or self._require()[1].find_media(media_id) is None:
                raise EditError("el medio del clip no está en el proyecto")

    def undo(self) -> None:
        with self._lock:
            self._require()
            try:
                self._stack.undo()
            except EditError as exc:
                raise ApiError(409, "Nada que deshacer", str(exc)) from exc
            self._journal({"undo": True})

    def redo(self) -> None:
        with self._lock:
            self._require()
            try:
                self._stack.redo()
            except EditError as exc:
                raise ApiError(409, "Nada que rehacer", str(exc)) from exc
            self._journal({"redo": True})

    # -------------------------------------------------------------------- medios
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

    def new_media_path(self, name: str) -> Path:
        """Ruta libre dentro de `<proyecto>/media/` para un archivo subido (nombre saneado)."""
        base = Path(name.replace("\\", "/")).name
        stem, suffix = Path(base).stem, Path(base).suffix.lower()
        if not UPLOAD_NAME_RE.match(stem) or not 2 <= len(suffix) <= 6:
            raise ApiError(422, "Nombre no válido", "Usa letras, números, espacios, - o _")
        with self._lock:
            folder = self._require()[0] / "media"
            folder.mkdir(exist_ok=True)
            candidate, n = folder / f"{stem}{suffix}", 1
            while candidate.exists():
                n += 1
                candidate = folder / f"{stem}-{n}{suffix}"
            return candidate

    def import_lut(self, path: str) -> str:
        """Copia una LUT `.cube` validada a la carpeta `luts/` del proyecto; devuelve su nombre."""
        source = Path(path)
        if not source.is_file() or not NAME_RE.match(source.name):
            raise ApiError(422, "LUT no válida", "Se espera un archivo .cube con nombre simple")
        try:
            data = source.read_bytes()
            validate_cube(data)
        except (OSError, LutError) as exc:
            raise ApiError(422, "LUT no válida", str(exc)) from exc
        with self._lock:
            folder = self._require()[0]
            target = folder / "luts"
            target.mkdir(exist_ok=True)
            (target / source.name).write_bytes(data)
        log_event("lut.imported")
        return source.name

    def project(self) -> Project:
        with self._lock:
            return self._require()[1]

    def folder(self) -> Path:
        with self._lock:
            return self._require()[0]

    def media(self, media_id: str) -> MediaRef:
        with self._lock:
            found = self._require()[1].find_media(media_id)
        if found is None:
            raise ApiError(404, "No existe", "Medio no encontrado")
        return found

    def thumbnail(self, media_id: str) -> Path:
        ref = self.media(media_id)
        try:
            return ensure_thumbnail(self._require()[0] / "cache", ref)
        except MediaError as exc:
            raise ApiError(404, "Sin miniatura", str(exc)) from exc

    def waveform(self, media_id: str) -> Path:
        ref = self.media(media_id)
        try:
            return ensure_waveform(self._require()[0] / "cache", ref)
        except MediaError as exc:
            raise ApiError(404, "Sin forma de onda", str(exc)) from exc

    def scope(self, kind: str, frame: int) -> Path:
        """PNG del osciloscopio del fotograma `frame` (se recalcula: depende de toda la edición)."""
        plan = self.render_plan()
        folder, _ = self._require()
        out_dir = folder / "cache" / "scopes"
        out_dir.mkdir(parents=True, exist_ok=True)
        target = out_dir / f"{kind}.png"
        try:
            return render_scope(plan, kind, frame, target)
        except RenderError as exc:
            raise ApiError(422, "No se pudo calcular el osciloscopio", str(exc)) from exc

    def proxy_status(self, media_id: str) -> str:
        """`unneeded` (el original ya es ligero), `ready`, `running` o `missing`."""
        folder, _ = self._require()
        ref = self.media(media_id)
        if not needs_proxy(ref):
            return "unneeded"
        if proxy_path(folder / "cache", ref).is_file():
            return "ready"
        with self._lock:
            return "running" if media_id in self._proxying else "missing"

    def proxy_file(self, media_id: str) -> Path | None:
        folder, _ = self._require()
        ref = self.media(media_id)
        path = proxy_path(folder / "cache", ref)
        return path if needs_proxy(ref) and path.is_file() else None

    def start_proxy(self, media_id: str) -> str:
        """Genera el proxy en un hilo (con tiempo máximo); devuelve el estado resultante."""
        status = self.proxy_status(media_id)
        if status != "missing":
            return status
        folder, _ = self._require()
        ref = self.media(media_id)
        with self._lock:
            self._proxying.add(media_id)

        def work() -> None:
            try:
                ensure_proxy(folder / "cache", ref)
            except (RenderError, OSError) as exc:
                log_event("proxy_failed", media=media_id, reason=str(exc)[:200])
            finally:
                with self._lock:
                    self._proxying.discard(media_id)

        threading.Thread(target=work, name=f"proxy-{media_id[:8]}", daemon=True).start()
        return "running"

    # -------------------------------------------------------------------- render
    def render_plan(self) -> RenderPlan:
        with self._lock:
            _, project = self._require()
            media = {m.id: m for m in project.media}
            try:
                return build_plan(
                    self._stack.timeline,
                    replace(project.settings),
                    media,
                    assets_dir=self._require()[0] / "luts",
                )
            except AIDividError as exc:
                raise ApiError(422, "No se puede exportar", str(exc)) from exc
