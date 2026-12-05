"""Modelos de la API (deben coincidir con contracts/openapi.yaml)."""

from __future__ import annotations

from typing import Literal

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


class MediaOut(_Strict):
    id: str
    kind: Literal["video", "audio", "image"]
    fingerprint: str
    duration_s: float | None = None
    width: int | None = None
    height: int | None = None
    video_codec: str | None = None
    audio_codec: str | None = None
