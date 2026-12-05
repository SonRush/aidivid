"""Cola de exportación en segundo plano (un trabajo a la vez), con progreso y cancelación."""

from __future__ import annotations

import queue
import threading
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from aidivid.obs import log_event
from aidivid.render.errors import RenderError
from aidivid.render.export import ExportCancelledError, export
from aidivid.render.plan import RenderPlan
from aidivid.render.profiles import Profile

Status = Literal["queued", "running", "done", "failed", "cancelled"]


@dataclass
class ExportJob:
    id: str
    profile: str
    status: Status = "queued"
    progress: float = 0.0
    error: str | None = None
    encoder: str | None = None
    duration_s: float | None = None
    cancel: threading.Event = field(default_factory=threading.Event, repr=False)
    plan: RenderPlan | None = field(default=None, repr=False)
    profile_obj: Profile | None = field(default=None, repr=False)
    output: Path | None = field(default=None, repr=False)
    loudness_lufs: float | None = None


class ExportManager:
    """Ejecuta exportaciones en un hilo; `submit` toma una instantánea inmutable del plan."""

    def __init__(self) -> None:
        self._jobs: dict[str, ExportJob] = {}
        self._queue: queue.Queue[str | None] = queue.Queue()
        self._lock = threading.Lock()
        self._worker = threading.Thread(target=self._loop, name="aidivid-export", daemon=True)
        self._worker.start()

    def submit(
        self, plan: RenderPlan, profile: Profile, output: Path, loudness_lufs: float | None = None
    ) -> ExportJob:
        job = ExportJob(id=str(uuid.uuid4()), profile=profile.id)
        job.plan, job.profile_obj, job.output = plan, profile, output
        job.loudness_lufs = loudness_lufs
        with self._lock:
            self._jobs[job.id] = job
        self._queue.put(job.id)
        log_event("export.queued", job_id=job.id, profile=profile.id)
        return job

    def get(self, job_id: str) -> ExportJob | None:
        with self._lock:
            return self._jobs.get(job_id)

    def list(self) -> list[ExportJob]:
        with self._lock:
            return list(self._jobs.values())

    def cancel(self, job_id: str) -> ExportJob | None:
        job = self.get(job_id)
        if job is None:
            return None
        job.cancel.set()
        if job.status == "queued":
            job.status = "cancelled"
        return job

    def shutdown(self) -> None:
        for job in self.list():
            job.cancel.set()
        self._queue.put(None)
        self._worker.join(timeout=10)

    def _loop(self) -> None:
        while (job_id := self._queue.get()) is not None:
            job = self.get(job_id)
            if job is None or job.status == "cancelled":
                continue
            self._run(job)

    def _run(self, job: ExportJob) -> None:
        if job.plan is None or job.profile_obj is None or job.output is None:  # pragma: no cover
            job.status, job.error = "failed", "trabajo incompleto"
            return
        job.status = "running"

        def progress(value: float) -> None:
            job.progress = value

        try:
            result = export(
                job.plan,
                job.profile_obj,
                job.output,
                on_progress=progress,
                cancel=job.cancel,
                loudness_lufs=job.loudness_lufs,
            )
        except ExportCancelledError:
            job.status = "cancelled"
        except RenderError as exc:
            job.status, job.error = "failed", str(exc)
        except Exception as exc:  # el hilo nunca debe morir por un trabajo
            job.status, job.error = "failed", f"error inesperado: {type(exc).__name__}"
        else:
            job.status, job.progress = "done", 1.0
            job.encoder, job.duration_s = result.encoder, result.duration_s
        log_event("export.finished", job_id=job.id, status=job.status)
