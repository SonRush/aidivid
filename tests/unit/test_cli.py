"""Pruebas de la interfaz de línea de comandos."""

from __future__ import annotations

import json

import pytest

from aidivid import __version__, cli


def test_version(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["version"]) == 0
    assert __version__ in capsys.readouterr().out


def test_doctor_texto(capsys: pytest.CaptureFixture[str]) -> None:
    code = cli.main(["doctor"])
    out = capsys.readouterr().out
    assert "diagnostico local" in out
    assert "Politica de red" in out or "Política de red" in out
    assert code in (0, 1)


def test_doctor_json(capsys: pytest.CaptureFixture[str]) -> None:
    code = cli.main(["doctor", "--json"])
    data = json.loads(capsys.readouterr().out)
    assert {c["id"] for c in data["checks"]} >= {"python", "network"}
    assert data["ok"] == (code == 0)


def test_sin_subcomando_es_error() -> None:
    with pytest.raises(SystemExit) as info:
        cli.main([])
    assert info.value.code == 2
