"""Meses sem dado por distribuidora (D-051): saem do treino e da avaliação."""

from datetime import date
from typing import Annotated

import typer

from risco_energia_ce.audit_cli.app import EXIT_SOURCE_ERROR, write_json
from risco_energia_ce.config import PANEL_WINDOW
from risco_energia_ce.model_cli.app import app
from risco_energia_ce.profiling.columns import connect
from risco_energia_ce.region_paths import RegionPaths
from risco_energia_ce.regions import get_region
from risco_energia_ce.validation.month_gaps import (
    GAP_SHARE,
    gap_summary,
    monthly_counts,
    read_period,
)


@app.command("gaps")
def gaps_cmd(state: Annotated[str, typer.Option("--state")]) -> None:
    """Meses com menos de 10% da mediana mensal de trechos do ano, por distribuidora."""
    region = get_region(state)
    paths = RegionPaths(region)
    sources = {d.slug: paths.distributor(d.slug).trechos for d in region.distributors}
    absent = [p.name for p in sources.values() if not p.exists()]
    if absent:
        typer.echo(f"Faltam trechos: {absent}. Rode `risco audit interruptions`.", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR)
    start, end = read_period(*(date.fromisoformat(d) for d in PANEL_WINDOW))
    con = connect()
    per = {slug: gap_summary(monthly_counts(con, p, start, end)) for slug, p in sources.items()}
    write_json(
        paths.report("meses_sem_dado"),
        {
            "limiar": GAP_SHARE,
            "periodo_lido": [start.isoformat(), end.isoformat()],
            "por_distribuidora": per,
        },
    )
    for slug, item in per.items():
        weak = item["mes_real_mais_fraco"]
        weakest = (
            f"{weak['mes']} ({weak['parcela_da_mediana']:.3f} da mediana)" if weak else "nenhum"
        )
        typer.echo(
            f"{slug}: sem dado {item['meses_sem_dado'] or 'nenhum'}; mês real mais fraco {weakest}"
        )
