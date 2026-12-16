"""Travas do holdout do estado: confirmação, avaliação única e configuração congelada."""

from pathlib import Path

import pytest
from typer.testing import CliRunner

from risco_energia_ce import cli, region_paths
from risco_energia_ce.modeling import region_protocol
from risco_energia_ce.modeling.holdout import gate_f1
from risco_energia_ce.modeling.protocol import HOLDOUT_MONTHS
from risco_energia_ce.modeling.region_evaluation import evaluate_region
from risco_energia_ce.reporting.region_model_report import render_region_holdout
from tests.unit.modeling.test_region_evaluation import inputs


def test_holdout_refuses_without_confirmation_frozen_config_or_twice(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(region_paths, "REPORTS_DIR", tmp_path)
    monkeypatch.setattr(region_protocol, "FROZEN", {})
    runner = CliRunner()
    out = runner.invoke(cli.app, ["model", "holdout", "--state", "sp"])
    assert out.exit_code != 0 and "--confirmo-avaliacao-unica" in out.output
    out = runner.invoke(
        cli.app, ["model", "holdout", "--state", "sp", "--confirmo-avaliacao-unica"]
    )
    assert out.exit_code != 0 and "não congelada" in out.output
    (tmp_path / "sp_f1_holdout.json").write_text("{}", encoding="utf-8")
    out = runner.invoke(
        cli.app, ["model", "holdout", "--state", "sp", "--confirmo-avaliacao-unica"]
    )
    assert out.exit_code != 0 and "segunda avaliação" in out.output


def test_holdout_path_runs_end_to_end_on_synthetic_data(tmp_path: Path) -> None:
    """Ensaio do caminho do holdout (jul–set) com dados sintéticos: nada pode quebrar no meio
    da avaliação única."""
    daily, windows = inputs(tmp_path, 334)  # até 30/09/2026
    result = evaluate_region(
        daily,
        windows,
        HOLDOUT_MONTHS,
        ["x", "y"],
        bootstrap_reps=5,
        allow_holdout=True,
        with_variant=False,
    )
    models = {"semana": "J1", "mes": "J1"}
    gate = gate_f1(result["universos"]["publicado"], models)
    assert gate["recomendacao"] in {"GO", "CONDITIONAL", "NO-GO"}
    counts = {
        "janelas": 1,
        "utilizaveis": 1,
        "publicadas": 1,
        "circuitos": 1,
        "circuitos_publicados": 1,
    }
    payload = {
        "avaliado_em": "2027-01-10T00:00:00+00:00",
        "configuracao": {
            "modelos_produto": models,
            "aprovada_em": "2027-01-09",
            "decisao": "D-052",
        },
        "gate": gate,
        "meses_sem_dado": {"y": ["2026-06-01"]},
        "janelas": {h: counts for h in ("semana", "mes")},
        **result,
    }
    text = render_region_holdout("São Paulo", payload)
    assert f"**Recomendação técnica: {gate['recomendacao']}.**" in text
