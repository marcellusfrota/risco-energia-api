"""Etapa 2 da auditoria (desenho §5): prevalência do rótulo, SP contra o Ceará, em 2025."""

from datetime import date
from typing import Annotated, Any

import typer

from risco_energia_ce.audit_cli.app import EXIT_SOURCE_ERROR, app, write_json
from risco_energia_ce.config import TRECHOS_PATH
from risco_energia_ce.profiling.columns import connect
from risco_energia_ce.region_paths import RegionPaths
from risco_energia_ce.regions import get_region
from risco_energia_ce.validation.window_prevalence import window_prevalence

# Ano inteiro e já publicado nos dois estados.
PERIOD = (date(2025, 1, 1), date(2026, 1, 1))


@app.command("prevalence")
def prevalence_cmd(state: Annotated[str, typer.Option("--state")]) -> None:
    """Prevalência por dia, semana e mês: cada distribuidora, o estado e o Ceará."""
    region = get_region(state)
    paths = RegionPaths(region)
    sources = {d.slug: paths.distributor(d.slug).trechos for d in region.distributors}
    missing = [str(p) for p in (*sources.values(), TRECHOS_PATH) if not p.exists()]
    if missing:
        typer.echo(f"Faltam trechos: {missing}. Rode `risco audit interruptions`.", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR)
    con = connect()
    payload: dict[str, Any] = {
        "por_distribuidora": {
            slug: window_prevalence(con, {slug: path}, *PERIOD) for slug, path in sources.items()
        },
        "estado": window_prevalence(con, sources, *PERIOD),
        "ceara": window_prevalence(con, {"enel_ce": TRECHOS_PATH}, *PERIOD),
    }
    write_json(paths.report("prevalencia"), payload)
    for name, item in (("estado", payload["estado"]), ("ceara", payload["ceara"])):
        rates = {h: item["janelas"][h]["prevalencia"] for h in item["janelas"]}
        typer.echo(f"{name}: {item['circuitos']} circuitos; prevalência {rates}")
