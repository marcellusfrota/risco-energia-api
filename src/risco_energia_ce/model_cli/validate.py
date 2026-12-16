"""Validação de jan–jun/2026 de um estado (desenho da Fase 2 §6). O holdout fica trancado."""

import time
from datetime import UTC, datetime
from typing import Annotated, Any

import typer

from risco_energia_ce.audit_cli.app import EXIT_SOURCE_ERROR, write_json
from risco_energia_ce.errors import RiscoEnergiaError
from risco_energia_ce.model_cli.app import app
from risco_energia_ce.model_cli.inputs import load_missing, load_published, panel_paths
from risco_energia_ce.modeling.holdout import PRIMARY_KEY
from risco_energia_ce.modeling.horizons import HORIZONS
from risco_energia_ce.modeling.protocol import VALIDATION_MONTHS
from risco_energia_ce.modeling.region_evaluation import evaluate_region
from risco_energia_ce.modeling.region_windows import region_daily, region_windows, window_counts
from risco_energia_ce.region_paths import RegionPaths
from risco_energia_ce.regions import get_region
from risco_energia_ce.reporting.region_model_report import render_region_validation


@app.command("validate")
def validate_cmd(
    state: Annotated[str, typer.Option("--state")],
    bootstrap_reps: Annotated[int, typer.Option(help="Reamostragens do bootstrap.")] = 200,
) -> None:
    """J1 (e a variante J1D) com a receita do Ceará na validação, por universo."""
    region = get_region(state)
    paths = RegionPaths(region)
    try:
        panels = panel_paths(paths)
        missing = load_missing(paths)
        published = load_published(paths)
    except RiscoEnergiaError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR) from exc
    started = time.monotonic()
    windows = {h: region_windows(panels, h, published, missing) for h in HORIZONS}
    daily = region_daily(panels, missing)
    result = evaluate_region(
        daily, windows, VALIDATION_MONTHS, list(panels), bootstrap_reps=bootstrap_reps
    )
    payload: dict[str, Any] = {
        "gerado_em": datetime.now(UTC).isoformat(timespec="seconds"),
        "duracao_s": round(time.monotonic() - started),
        "meses_sem_dado": {s: [m.isoformat() for m in ms] for s, ms in missing.items() if ms},
        "janelas": {h: window_counts(w) for h, w in windows.items()},
        **result,
    }
    write_json(paths.report("f1_validacao"), payload)
    paths.report("f1_validacao", "md").write_text(
        render_region_validation(region.name, payload), encoding="utf-8", newline="\n"
    )
    for h in HORIZONS:
        v = result["universos"]["publicado"]["resultados"][PRIMARY_KEY.format(horizon=h)]
        j1 = v["validacao"]["J1"]
        verdict = "atendida" if result["J1D_vs_J1"][h]["regra_atendida"] else "não atendida"
        typer.echo(
            f"{h}: J1 Brier skill {j1['brier_skill_vs_B0']:.3f}, ECE {j1['ece']:.4f}, "
            f"ROC-AUC {j1['roc_auc']:.3f}; J1D regra {verdict}"
        )
    typer.echo(f"Relatório: {paths.report('f1_validacao', 'md')}")
