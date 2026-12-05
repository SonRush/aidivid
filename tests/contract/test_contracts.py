"""Pruebas de los contratos de la Fase 1: OpenAPI 3.1 y esquema de `project.json` v1."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import yaml
from jsonschema import Draft202012Validator, ValidationError
from openapi_spec_validator import validate

ROOT = Path(__file__).resolve().parents[2]
CONTRACTS = ROOT / "contracts"
UUID_A = "6f1c1d2e-0b1a-4c3e-9a55-1d2f3a4b5c6d"
UUID_B = "0a7e9c3b-52d1-4f6a-8b90-aa11bb22cc33"
HASH = "sha256:" + "ab" * 32


def _valid_project() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "id": UUID_A,
        "name": "Mi proyecto",
        "created_at": "2026-12-05T10:00:00Z",
        "updated_at": "2026-12-05T10:00:00Z",
        "timeline_file": "project.otio",
        "settings": {
            "frame_rate": {"num": 30000, "den": 1001},
            "resolution": {"width": 1920, "height": 1080},
            "audio_sample_rate": 48000,
        },
        "media": [
            {
                "id": UUID_B,
                "path": "media/clip.mp4",
                "kind": "video",
                "fingerprint": HASH,
                "duration_s": 12.5,
                "width": 1920,
                "height": 1080,
                "video_codec": "h264",
                "audio_codec": "aac",
            }
        ],
    }


@pytest.fixture(scope="module")
def validator() -> Draft202012Validator:
    schema = json.loads(
        (ROOT / "src" / "aidivid" / "core" / "project.schema.json").read_text(encoding="utf-8")
    )
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema, format_checker=Draft202012Validator.FORMAT_CHECKER)


def test_openapi_is_valid_3_1() -> None:
    spec = yaml.safe_load((CONTRACTS / "openapi.yaml").read_text(encoding="utf-8"))
    assert spec["openapi"].startswith("3.1")
    validate(spec)


def test_openapi_requires_auth_except_health() -> None:
    spec = yaml.safe_load((CONTRACTS / "openapi.yaml").read_text(encoding="utf-8"))
    assert spec["security"] == [{"bearerAuth": []}]
    open_ops = [
        (path, method)
        for path, item in spec["paths"].items()
        for method, op in item.items()
        if op.get("security") == []
    ]
    assert open_ops == [("/health", "get")]


def test_valid_project_passes(validator: Draft202012Validator) -> None:
    validator.validate(_valid_project())


@pytest.mark.parametrize(
    "mutate",
    [
        lambda p: p.pop("schema_version"),
        lambda p: p.update(schema_version=2),
        lambda p: p.update(extra="no permitido"),
        lambda p: p.update(id="no-es-uuid"),
        lambda p: p["settings"]["frame_rate"].update(den=0),
        lambda p: p["settings"].update(audio_sample_rate=12345),
        lambda p: p["media"][0].update(fingerprint="md5:abc"),
        lambda p: p["media"][0].update(kind="3d"),
        lambda p: p.update(timeline_file="../fuera.otio"),
    ],
)
def test_invalid_projects_are_rejected(validator: Draft202012Validator, mutate: Any) -> None:
    project = _valid_project()
    mutate(project)
    with pytest.raises(ValidationError):
        validator.validate(project)
