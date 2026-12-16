"""Avaliação ÚNICA do holdout (jul–set/2026) de um estado, com a configuração congelada."""

from datetime import UTC, datetime
from typing import Annotated, Any

import typer

from risco_energia_ce.audit_cli.app import EXIT_SOURCE_ERROR, write_json
from risco_energia_ce.errors import RiscoEnergiaError
from risco_energia_ce.model_cli.app import app
from risco_energia_ce.model_cli.inputs import (
    as_months,
    load_last_published,
    load_published,
    measure_missing,
    panel_paths,
)
from risco_energia_ce.modeling import region_protocol
from risco_energia_ce.modeling.holdout import gate_f1
from risco_energia_ce.modeling.horizons import HORIZONS, INDICATOR_MODEL
from risco_energia_ce.modeling.protocol import HOLDOUT_MONTHS
from risco_energia_ce.modeling.region_evaluation import evaluate_region
from risco_energia_ce.modeling.region_windows import region_daily, region_windows, window_counts
from risco_energia_ce.region_paths import RegionPaths
from risco_energia_ce.regions import get_region
from risco_energia_ce.reporting.region_model_report import render_region_holdout


@app.command("holdout")
def holdout_cmd(
    state: Annotated[str, typer.Option("--state")],
    confirmo: Annotated[
        bool,
        typer.Option(
            "--confirmo-avaliacao-unica",
            help="Confirma a avaliação única do holdout, depois da aprovação do usuário.",
        ),
    ] = False,
    bootstrap_reps: Annotated[int, typer.Option(help="Reamostragens do bootstrap.")] = 200,
) -> None:
    """Avaliação ÚNICA do holdout (jul–set/2026) do estado. Recusa sem a confirmação, sem a
    configuração congelada e numa segunda vez."""
    region = get_region(state)
    paths = RegionPaths(region)
    evidence = paths.report("f1_holdout")
    if evidence.exists():
        typer.echo(
            f"O holdout de {region.name} já foi avaliado ({evidence.name}); não existe segunda "
            "avaliação.",
            err=True,
        )
        raise typer.Exit(EXIT_SOURCE_ERROR)
    if not confirmo:
        typer.echo(
            "Avaliação única e sem volta: rode com --confirmo-avaliacao-unica, só depois da "
            "aprovação do usuário.",
            err=True,
        )
        raise typer.Exit(EXIT_SOURCE_ERROR)
    frozen = region_protocol.FROZEN.get(region.code)
    if frozen is None:
        typer.echo(
            f"Configuração de {region.name} não congelada: falta a aprovação do usuário.",
            err=True,
        )
        raise typer.Exit(EXIT_SOURCE_ERROR)
    try:
        panels = panel_paths(paths)
        published = load_published(paths)
        last = load_last_published(paths)
        missing_now = as_months(measure_missing(paths))
    except RiscoEnergiaError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR) from exc
    problems = region_protocol.holdout_problems(frozen, last, missing_now)
    if problems:
        typer.echo("Holdout recusado: " + "; ".join(problems), err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR)
    started = datetime.now(UTC).isoformat(timespec="seconds")
    missing = dict(frozen.missing_months)
    windows = {h: region_windows(panels, h, published, missing) for h in HORIZONS}
    result = evaluate_region(
        region_daily(panels, missing),
        windows,
        HOLDOUT_MONTHS,
        list(panels),
        bootstrap_reps=bootstrap_reps,
        allow_holdout=True,
        with_variant=INDICATOR_MODEL in frozen.product_models.values(),
    )
    models = dict(frozen.product_models)
    payload: dict[str, Any] = {
        "avaliado_em": started,
        "configuracao": {
            "modelos_produto": models,
            "aprovada_em": frozen.approved_on.isoformat(),
            "decisao": frozen.decision,
            "universo_do_gate": "publicado (D-049)",
        },
        "gate": gate_f1(result["universos"]["publicado"], models),
        "meses_sem_dado": {s: [m.isoformat() for m in ms] for s, ms in missing.items() if ms},
        "janelas": {h: window_counts(w) for h, w in windows.items()},
        **result,
    }
    paths.report("f1_holdout", "md").write_text(
        render_region_holdout(region.name, payload), encoding="utf-8", newline="\n"
    )
    # O JSON por último: a existência dele é a trava contra uma segunda avaliação.
    write_json(evidence, payload)
    typer.echo(f"Recomendação do gate SP-F1: {payload['gate']['recomendacao']}")
    typer.echo(f"Relatório: {paths.report('f1_holdout', 'md')}")
