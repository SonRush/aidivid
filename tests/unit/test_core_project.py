from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from aidivid.core.errors import NewerSchemaError, ProjectError
from aidivid.core.migrations import Migration, migrate
from aidivid.core.project import MediaRef, Project, project_from_dict, validate_project_dict
from aidivid.storage import create_project, load_project, save_project

HASH = "sha256:" + "cd" * 32


def _ref() -> MediaRef:
    return MediaRef(
        id="0a7e9c3b-52d1-4f6a-8b90-aa11bb22cc33",
        path="/x/clip.mp4",
        kind="video",
        fingerprint=HASH,
        duration_s=1.5,
        width=320,
        height=240,
        video_codec="h264",
    )


def test_roundtrip_dict() -> None:
    project = Project.new("Demo").with_media(_ref())
    assert project_from_dict(project.to_dict()) == project


def test_find_media() -> None:
    project = Project.new("Demo").with_media(_ref())
    assert project.find_media(_ref().id) == _ref()
    assert project.find_media("otro") is None


def test_invalid_dict_rejected_with_location() -> None:
    data = Project.new("Demo").to_dict()
    data["settings"]["resolution"]["width"] = 1
    with pytest.raises(ProjectError, match="resolution"):
        validate_project_dict(data)


def test_migrate_current_is_identity_and_copies() -> None:
    data = Project.new("Demo").to_dict()
    result = migrate(data)
    assert result == data
    assert result is not data


def test_migrate_runs_chain_in_order() -> None:
    def v1_to_v2(d: dict[str, Any]) -> dict[str, Any]:
        d["nuevo"] = "a"
        return d

    def v2_to_v3(d: dict[str, Any]) -> dict[str, Any]:
        d["nuevo"] += "b"
        return d

    steps: dict[int, Migration] = {1: v1_to_v2, 2: v2_to_v3}
    source = {"schema_version": 1}
    result = migrate(source, current=3, migrations=steps)
    assert result == {"schema_version": 3, "nuevo": "ab"}
    assert source == {"schema_version": 1}  # la entrada no se muta


def test_migrate_missing_step_fails() -> None:
    with pytest.raises(ProjectError, match="no hay migración"):
        migrate({"schema_version": 1}, current=2, migrations={})


def test_newer_schema_is_rejected_clearly() -> None:
    with pytest.raises(NewerSchemaError, match="v9"):
        migrate({"schema_version": 9})


@pytest.mark.parametrize("bad", [None, "1", 0, True, -1])
def test_bad_schema_version(bad: object) -> None:
    with pytest.raises(ProjectError):
        migrate({"schema_version": bad})


def test_storage_create_load_save(tmp_path: Path) -> None:
    folder = tmp_path / "p"
    project = create_project(folder, "Demo")
    assert load_project(folder) == project
    updated = project.with_media(_ref())
    save_project(folder, updated)
    assert load_project(folder) == updated
    assert not list(folder.glob(".project-*.tmp"))  # sin temporales


def test_storage_refuses_overwrite_and_missing(tmp_path: Path) -> None:
    create_project(tmp_path / "p", "A")
    with pytest.raises(ProjectError, match="ya contiene"):
        create_project(tmp_path / "p", "B")
    with pytest.raises(ProjectError, match="no contiene"):
        load_project(tmp_path / "vacio")


@pytest.mark.parametrize("content", ["no es json", "[1, 2]", "{}"])
def test_storage_rejects_garbage(tmp_path: Path, content: str) -> None:
    (tmp_path / "project.json").write_text(content, encoding="utf-8")
    with pytest.raises(ProjectError):
        load_project(tmp_path)


def test_storage_newer_version_not_corrupted(tmp_path: Path) -> None:
    data = Project.new("X").to_dict()
    data["schema_version"] = 99
    raw = json.dumps(data)
    (tmp_path / "project.json").write_text(raw, encoding="utf-8")
    with pytest.raises(NewerSchemaError):
        load_project(tmp_path)
    assert (tmp_path / "project.json").read_text(encoding="utf-8") == raw
