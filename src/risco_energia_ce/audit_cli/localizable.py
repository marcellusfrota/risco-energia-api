"""Trechos localizáveis por município: gate SP-0 (D-049), sem quase-duplicados (D-057)."""

import json
from typing import Annotated

import typer

from risco_energia_ce.audit_cli.app import EXIT_SOURCE_ERROR, app, write_json
from risco_energia_ce.geo.granularity import REPRESENTABLE_MIN
from risco_energia_ce.geo.municipality_coverage import MUNICIPALITY_YEAR
from risco_energia_ce.geo.municipality_localizable import (
    localizable_by_municipality,
    localizable_summary,
)
from risco_energia_ce.profiling.columns import connect
from risco_energia_ce.region_paths import RegionPaths
from risco_energia_ce.regions import get_region


@app.command("municipal-localizable")
def municipal_localizable_cmd(state: Annotated[str, typer.Option("--state")]) -> None:
    """Parcela de trechos localizáveis por município, somando as distribuidoras do estado."""
    region = get_region(state)
    paths = RegionPaths(region)
    audits = {
        d.slug: paths.distributor(d.slug).join_audit
        for d in region.distributors
        if paths.distributor(d.slug).join_audit.exists()
    }
    missing = sorted({d.slug for d in region.distributors} - set(audits))
    coverage_report = paths.report("municipios")
    if missing or not coverage_report.exists():
        typer.echo(
            f"Faltam a junção de {missing or 'nenhuma'} ou {coverage_report.name}: "
            "rode `network` e `municipalities` antes.",
            err=True,
        )
        raise typer.Exit(EXIT_SOURCE_ERROR)
    trechos = {slug: paths.distributor(slug).trechos for slug in audits}
    if absent := sorted(slug for slug, path in trechos.items() if not path.exists()):
        typer.echo(f"Faltam os trechos de {absent}: rode `interruptions` antes.", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR)
    coverage = json.loads(coverage_report.read_text(encoding="utf-8"))["cobertura"]
    if coverage is None:
        typer.echo(f"{coverage_report.name} sem cobertura: falta a lista do IBGE.", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR)
    table = localizable_by_municipality(connect(), audits, region.ibge_prefix, trechos=trechos)
    summary = localizable_summary(table, coverage["lista"], region.capital_ibge)
    write_json(
        paths.report("localizaveis_municipio"),
        {
            "ano": MUNICIPALITY_YEAR,
            "limiar": REPRESENTABLE_MIN,
            "base": (
                "todos os trechos do ano com código IBGE do estado, sem os quase-duplicados "
                "(D-046), somando as distribuidoras"
            ),
            **summary,
            "municipios": table.to_dict(orient="records"),
        },
    )
    own = summary["ficha_propria"]
    typer.echo(
        f"{own['passam']} de {own['municipios']} municípios com ficha própria passam; "
        f"{own['uc_que_passam']} de {own['uc_total']} consumidores. "
        f"Capital: {summary['capital']['parcela_localizavel']}"
    )
