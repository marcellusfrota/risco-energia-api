"""Comandos da rotina na nuvem: `risco product files` e `risco product due`."""

import json
from pathlib import Path

import pytest
from click.testing import Result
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


def _release(folder: Path, uf: str, data_until: str) -> None:
    body = {
        "dados": {
            "previsao": {
                "dados_ate": data_until,
                "semana_inicio": "2027-01-04",
                "mes_inicio": "2027-01-01",
            },
            "municipios": [],
            "distribuidoras": [],
        }
    }
    folder.mkdir(exist_ok=True)
    (folder / f"{uf}.json").write_text(json.dumps(body), encoding="utf-8")


@pytest.fixture
def release(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> tuple[Path, Path]:
    """CE com dados mais novos; SP com dados que voltaram no tempo."""
    before, after = tmp_path / "anterior", tmp_path / "publicacao"
    for uf, old, new in (("ce", "2026-09-30", "2026-10-31"), ("sp", "2026-10-31", "2026-09-30")):
        _release(before, uf, old)
        _release(after, uf, new)
    monkeypatch.setattr(routine, "PUBLICATION_DIR", after)
    return before, after


def _data_until(folder: Path, uf: str) -> str:
    body = json.loads((folder / f"{uf}.json").read_text(encoding="utf-8"))
    return str(body["dados"]["previsao"]["dados_ate"])


def _check_release(before: Path, *extra: str) -> Result:
    args = ["product", "check-release", "--anterior", str(before), "--hoje", "2026-12-29", *extra]
    return CliRunner().invoke(app, args)


def test_a_blocked_state_goes_back_and_the_other_stays(release: tuple[Path, Path]) -> None:
    before, after = release
    result = _check_release(before)
    assert result.exit_code == 5
    assert _data_until(after, "ce") == "2026-10-31"
    assert _data_until(after, "sp") == "2026-10-31"  # a versão anterior de SP voltou
    assert "SP" in result.stdout
    assert "30/09/2026" in result.stdout


def test_release_by_hand_shows_the_problems_and_keeps_the_new_files(
    release: tuple[Path, Path],
) -> None:
    before, after = release
    result = _check_release(before, "--liberar")
    assert result.exit_code == 0
    assert _data_until(after, "sp") == "2026-09-30"
    assert "30/09/2026" in result.stdout


def test_release_without_problems(release: tuple[Path, Path]) -> None:
    before, after = release
    _release(after, "sp", "2026-11-30")
    result = _check_release(before)
    assert result.exit_code == 0
    assert _data_until(after, "sp") == "2026-11-30"


def test_release_needs_the_new_file(release: tuple[Path, Path]) -> None:
    before, after = release
    (after / "ce.json").unlink()
    result = _check_release(before)
    assert result.exit_code == 5
    assert _data_until(after, "ce") == "2026-09-30"


def test_a_blocked_first_publication_does_not_stay_behind(release: tuple[Path, Path]) -> None:
    before, after = release
    (before / "sp.json").unlink()
    body = json.loads((after / "sp.json").read_text(encoding="utf-8"))
    body["dados"]["previsao"]["semana_inicio"] = "2026-12-28"
    (after / "sp.json").write_text(json.dumps(body), encoding="utf-8")
    assert _check_release(before).exit_code == 5
    assert not (after / "sp.json").exists()
