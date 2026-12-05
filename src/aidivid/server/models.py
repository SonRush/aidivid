"""Modelos de la API (deben coincidir con contracts/openapi.yaml)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Health(_Strict):
    status: Literal["ok"] = "ok"
    version: str


class CreateProject(_Strict):
    folder: str = Field(min_length=1)
    name: str = Field(min_length=1, max_length=200)


class OpenProject(_Strict):
    folder: str = Field(min_length=1)


class ImportMedia(_Strict):
    path: str = Field(min_length=1)


class ProjectOut(_Strict):
    id: str
    name: str
    schema_version: int
    recovered_commands: int = 0


class MediaOut(_Strict):
    id: str
    kind: Literal["video", "audio", "image"]
    fingerprint: str
    duration_s: float | None = None
    width: int | None = None
    height: int | None = None
    video_codec: str | None = None
    audio_codec: str | None = None


class FrameRate(_Strict):
    num: int
    den: int


class ClipOut(_Strict):
    id: str
    media_id: str
    start: int
    source_in: int
    duration: int


class TrackOut(_Strict):
    id: str
    kind: Literal["video", "audio"]
    clips: list[ClipOut]


class MarkerOut(_Strict):
    id: str
    frame: int
    label: str


class TimelineOut(_Strict):
    fps: FrameRate
    duration: int
    tracks: list[TrackOut]
    markers: list[MarkerOut]
    can_undo: bool
    can_redo: bool


class CommandIn(_Strict):
    op: str
    args: dict[str, Any] = Field(default_factory=dict)


class TransactionIn(_Strict):
    commands: list[CommandIn] = Field(min_length=1, max_length=500)


class ProfileOut(_Strict):
    id: str
    label: str
    container: str
    extension: str
    available: bool


class CreateExport(_Strict):
    profile: str
    output: str = Field(min_length=1)
    overwrite: bool = False


class ExportOut(_Strict):
    id: str
    profile: str
    status: Literal["queued", "running", "done", "failed", "cancelled"]
    progress: float
    error: str | None = None
    encoder: str | None = None
    duration_s: float | None = None
