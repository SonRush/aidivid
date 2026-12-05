"""Pruebas del diagnóstico local (sin red, con dependencias inyectadas)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from aidivid import doctor
from aidivid.doctor import Check, Status


def test_python_ok_y_fallo() -> None:
    assert doctor.check_python((3, 12, 1)).status is Status.OK
    assert doctor.check_python((3, 13, 0)).status is Status.OK
    bad = doctor.check_python((3, 11, 9))
    assert bad.status is Status.FAIL
    assert bad.remedy is not None


@pytest.mark.parametrize(
    ("system", "expected"),
    [("Windows", Status.OK), ("Linux", Status.WARN), ("Darwin", Status.WARN)],
)
def test_platform(system: str, expected: Status) -> None:
    assert doctor.check_platform(system, "AMD64").status is expected


def test_ffmpeg_ausente_es_aviso() -> None:
    result = doctor.check_ffmpeg(which=lambda _: None, environ={})
    assert result.status is Status.WARN
    assert result.remedy is not None


def test_ffmpeg_version_detectada() -> None:
    result = doctor.check_ffmpeg(
        which=lambda _: "ffmpeg",
        runner=lambda _: "ffmpeg version 7.1.1 Copyright (c) 2000-2025\n",
        environ={},
    )
    assert result.status is Status.OK
    assert "7.1.1" in result.detail


def test_ffmpeg_usa_variable_de_entorno() -> None:
    seen: list[list[str]] = []

    def runner(args: list[str]) -> str:
        seen.append(args)
        return "ffprobe version 7.0 x\n"

    result = doctor.check_ffmpeg(
        which=lambda _: None, runner=runner, environ={"AIDIVID_FFPROBE": "X"}, tool="ffprobe"
    )
    assert result.status is Status.OK
    assert seen == [["X", "-version"]]


def test_ffmpeg_salida_ilegible() -> None:
    result = doctor.check_ffmpeg(which=lambda _: "ffmpeg", runner=lambda _: "basura", environ={})
    assert result.status is Status.WARN


def test_disk(tmp_path: Path) -> None:
    assert doctor.check_disk(tmp_path, min_gb=0.0).status is Status.OK
    assert doctor.check_disk(tmp_path, min_gb=10**9).status is Status.WARN
    assert doctor.check_disk(tmp_path / "no-existe", min_gb=0.0).status is Status.WARN


def test_disk_no_imprime_rutas(tmp_path: Path) -> None:
    assert str(tmp_path) not in doctor.check_disk(tmp_path, min_gb=0.0).detail


def test_gpu() -> None:
    assert doctor.check_gpu(which=lambda _: None).status is Status.WARN
    assert doctor.check_gpu(which=lambda _: "x", runner=lambda _: None).status is Status.WARN
    assert doctor.check_gpu(which=lambda _: "x", runner=lambda _: "  \n").status is Status.WARN
    ok = doctor.check_gpu(which=lambda _: "x", runner=lambda _: "RTX 4070, 12282 MiB\n")
    assert ok.status is Status.OK
    assert "RTX" in ok.detail


def test_uv() -> None:
    assert doctor.check_uv(which=lambda _: "uv").status is Status.OK
    assert doctor.check_uv(which=lambda _: None).status is Status.WARN


def test_politica_de_red_declarada() -> None:
    result = doctor.check_network_policy()
    assert result.status is Status.OK
    assert "no realiza llamadas de red" in result.detail


def test_exit_code() -> None:
    ok = Check("a", "A", Status.OK, "x")
    warn = Check("b", "B", Status.WARN, "x")
    fail = Check("c", "C", Status.FAIL, "x")
    assert doctor.exit_code([ok, warn]) == 0
    assert doctor.exit_code([ok, fail]) == 1


def test_render_text_y_json() -> None:
    checks = [
        Check("a", "A", Status.OK, "bien"),
        Check("b", "B", Status.WARN, "regular", "arregla esto"),
        Check("c", "C", Status.FAIL, "mal", "arregla aquello"),
    ]
    text = doctor.render_text(checks)
    assert "1 fallo(s), 1 aviso(s)" in text
    assert "arregla esto" in text
    data = json.loads(doctor.render_json(checks))
    assert data["ok"] is False
    assert [c["status"] for c in data["checks"]] == ["ok", "warn", "fail"]


def test_run_tool_con_comando_inexistente() -> None:
    assert doctor.run_tool(["aidivid-herramienta-que-no-existe"]) is None


def test_run_checks_devuelve_todos_los_chequeos() -> None:
    ids = [c.id for c in doctor.run_checks()]
    assert ids == [
        "python",
        "platform",
        "uv",
        "ffmpeg",
        "ffprobe",
        "h264",
        "gpu",
        "disk",
        "network",
    ]


def test_h264_encoder_check() -> None:
    from aidivid.doctor import Status, check_h264_encoder  # noqa: PLC0415

    ok = check_h264_encoder(frozenset({"libx264", "h264_nvenc", "otro"}))
    assert ok.status is Status.OK
    assert ok.detail == "libx264, h264_nvenc"
    lgpl = check_h264_encoder(frozenset({"libvpx-vp9"}))
    assert lgpl.status is Status.WARN
    assert lgpl.remedy
