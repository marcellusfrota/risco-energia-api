"""`risco product files`: a lista que o envio para a nuvem lê."""

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from risco_energia_ce.cli import app
from risco_energia_ce.product_cli import routine


def test_files_command_prints_the_groups(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    (tmp_path / "estado.json").write_bytes(b"{}")
    monkeypatch.setattr(routine, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(routine, "load_state", lambda path: {2026: None})
    monkeypatch.setattr(
        routine, "product_bundle", lambda state: {"estado": [tmp_path / "estado.json"]}
    )
    result = CliRunner().invoke(app, ["product", "files"])
    assert result.exit_code == 0
    assert json.loads(result.stdout) == {"grupos": {"estado": ["estado.json"]}}


def test_files_command_without_state_exits_with_source_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(routine, "load_state", lambda path: {})
    result = CliRunner().invoke(app, ["product", "files"])
    assert result.exit_code == 2
