"""Comandos da rotina na nuvem: `risco product files` e `risco product due`."""

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from risco_energia_ce.cli import app
from risco_energia_ce.product.update import UpdatePlan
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


def _publish(folder: Path, uf: str, week: str) -> None:
    body = {"dados": {"previsao": {"semana_inicio": week, "mes_inicio": "2027-01-01"}}}
    (folder / f"{uf}.json").write_text(json.dumps(body), encoding="utf-8")


@pytest.fixture
def published(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    for uf in ("ce", "sp"):
        _publish(tmp_path, uf, "2026-12-28")
    monkeypatch.setattr(routine, "PUBLICATION_DIR", tmp_path)
    monkeypatch.setattr(routine, "load_state", lambda path: {2026: None})
    return tmp_path


def test_due_command_prints_the_decision(monkeypatch: pytest.MonkeyPatch, published: Path) -> None:
    monkeypatch.setattr(routine, "catalog_plan", lambda state: UpdatePlan((), (), ()))
    result = CliRunner().invoke(app, ["product", "due", "--hoje", "2026-12-28"])
    assert result.exit_code == 0
    assert json.loads(result.stdout) == {"acao": "nada", "motivos": [], "catalogo_ok": True}


def test_due_command_with_a_state_missing_and_aneel_offline(
    monkeypatch: pytest.MonkeyPatch, published: Path
) -> None:
    (published / "sp.json").unlink()
    monkeypatch.setattr(routine, "catalog_plan", lambda state: None)
    result = CliRunner().invoke(app, ["product", "due", "--hoje", "2026-12-28"])
    assert result.exit_code == 0
    body = json.loads(result.stdout)
    assert (body["acao"], body["catalogo_ok"]) == ("publicar", False)


def test_due_command_without_state_exits_with_source_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(routine, "load_state", lambda path: {})
    assert CliRunner().invoke(app, ["product", "due"]).exit_code == 2
