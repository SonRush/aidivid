"""Modelo de proyecto v1 (inmutable) y validación contra el esquema JSON."""

from __future__ import annotations

import json
import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from functools import cache
from importlib import resources
from typing import Any, Literal

from jsonschema import Draft202012Validator

from aidivid.core.errors import ProjectError
from aidivid.core.migrations import CURRENT_SCHEMA_VERSION, migrate

MediaKind = Literal["video", "audio", "image"]
TIMELINE_FILE = "project.otio"


def utc_now() -> str:
    """Marca de tiempo UTC en formato RFC 3339 (segundos)."""
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass(frozen=True)
class MediaRef:
    """Medio referenciado por el proyecto (no se copia)."""

    id: str
    path: str
    kind: MediaKind
    fingerprint: str
    duration_s: float | None = None
    width: int | None = None
    height: int | None = None
    video_codec: str | None = None
    audio_codec: str | None = None

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "id": self.id,
            "path": self.path,
            "kind": self.kind,
            "fingerprint": self.fingerprint,
        }
        optional = {
            "duration_s": self.duration_s,
            "width": self.width,
            "height": self.height,
            "video_codec": self.video_codec,
            "audio_codec": self.audio_codec,
        }
        data.update({k: v for k, v in optional.items() if v is not None})
        return data


@dataclass(frozen=True)
class Settings:
    """Ajustes de salida del proyecto."""

    frame_rate: tuple[int, int] = (30, 1)
    resolution: tuple[int, int] = (1920, 1080)
    audio_sample_rate: int = 48000


@dataclass(frozen=True)
class Project:
    """Estado persistente de un proyecto (metadatos, ajustes y registro de medios)."""

    id: str
    name: str
    created_at: str
    updated_at: str
    settings: Settings = field(default_factory=Settings)
    media: tuple[MediaRef, ...] = ()
    schema_version: int = CURRENT_SCHEMA_VERSION

    @classmethod
    def new(cls, name: str, frame_rate: tuple[int, int] = (30, 1)) -> Project:
        now = utc_now()
        return cls(
            id=str(uuid.uuid4()),
            name=name,
            created_at=now,
            updated_at=now,
            settings=Settings(frame_rate=frame_rate),
        )

    def with_media(self, ref: MediaRef) -> Project:
        return replace(self, media=(*self.media, ref), updated_at=utc_now())

    def find_media(self, media_id: str) -> MediaRef | None:
        return next((m for m in self.media if m.id == media_id), None)

    def to_dict(self) -> dict[str, Any]:
        fr_num, fr_den = self.settings.frame_rate
        width, height = self.settings.resolution
        return {
            "schema_version": self.schema_version,
            "id": self.id,
            "name": self.name,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "timeline_file": TIMELINE_FILE,
            "settings": {
                "frame_rate": {"num": fr_num, "den": fr_den},
                "resolution": {"width": width, "height": height},
                "audio_sample_rate": self.settings.audio_sample_rate,
            },
            "media": [m.to_dict() for m in self.media],
        }


@cache
def _validator() -> Draft202012Validator:
    text = resources.files("aidivid.core").joinpath("project.schema.json").read_text("utf-8")
    schema = json.loads(text)
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema, format_checker=Draft202012Validator.FORMAT_CHECKER)


def validate_project_dict(data: Mapping[str, Any]) -> None:
    """Valida contra el esquema v1; lanza `ProjectError` con la primera causa."""
    errors = sorted(_validator().iter_errors(dict(data)), key=lambda e: list(e.absolute_path))
    if errors:
        first = errors[0]
        where = "/".join(str(p) for p in first.absolute_path) or "(raíz)"
        raise ProjectError(f"project.json inválido en {where}: {first.message}")


def project_from_dict(data: Mapping[str, Any]) -> Project:
    """Migra (si hace falta), valida y construye un `Project`."""
    migrated = migrate(data)
    validate_project_dict(migrated)
    settings = migrated["settings"]
    return Project(
        id=migrated["id"],
        name=migrated["name"],
        created_at=migrated["created_at"],
        updated_at=migrated["updated_at"],
        settings=Settings(
            frame_rate=(settings["frame_rate"]["num"], settings["frame_rate"]["den"]),
            resolution=(settings["resolution"]["width"], settings["resolution"]["height"]),
            audio_sample_rate=settings["audio_sample_rate"],
        ),
        media=tuple(MediaRef(**m) for m in migrated["media"]),
        schema_version=migrated["schema_version"],
    )
