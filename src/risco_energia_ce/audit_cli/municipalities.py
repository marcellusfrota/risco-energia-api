"""Etapas 5 e 6 da auditoria (desenho §5): município, cobertura e checagens da ficha."""

from typing import Annotated, Any

import pandas as pd
import typer

from risco_energia_ce.audit_cli.app import EXIT_SOURCE_ERROR, app, write_json
from risco_energia_ce.config import SITE_MIN_UC
from risco_energia_ce.geo.municipality_coverage import (
    MUNICIPALITY_YEAR,
    circuit_table,
    dominant_municipalities,
    municipality_coverage,
    municipality_evidence,
    served_municipalities,
    sheet_checks,
)
from risco_energia_ce.profiling.columns import connect
from risco_energia_ce.region_paths import RegionPaths
from risco_energia_ce.regions import get_region
from risco_energia_ce.sources.ibge_localities import load_municipalities


@app.command("municipalities")
def municipalities_cmd(state: Annotated[str, typer.Option("--state")]) -> None:
    """Município dominante e acerto por distribuidora; cobertura dos municípios do estado.

    Sem a lista do IBGE, grava a parte por distribuidora e sai com erro, sem a cobertura.
    """
    region = get_region(state)
    paths = RegionPaths(region)
    con = connect()
    evidence: dict[str, Any] = {}
    tables, trechos = [], {}
    for d in region.distributors:
        dp = paths.distributor(d.slug)
        needed = (dp.shapes, dp.consumers, dp.trechos, dp.join_audit)
        if not all(p.exists() for p in needed):
            evidence[d.slug] = {"status": "sem rede extraída ou sem junção"}
            continue
        # O acerto mede o código publicado (método do Ceará); a ficha usa o circuito da BDGD.
        dom = dominant_municipalities(con, dp.join_audit, MUNICIPALITY_YEAR, key="ctmt_cod_id")
        circuits = circuit_table(
            dom, pd.read_parquet(dp.consumers), pd.read_parquet(dp.shapes), d.slug
        )
        evidence[d.slug] = {
            "municipio": municipality_evidence(con, dp.trechos, region.ibge_prefix),
            "ficha": sheet_checks(circuits, region.ibge_prefix, SITE_MIN_UC),
        }
        tables.append(circuits)
        trechos[d.slug] = dp.trechos
    if not tables:
        typer.echo("Nenhuma distribuidora com rede extraída.", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR)
    circuits_all = pd.concat(tables, ignore_index=True)
    served = served_municipalities(con, trechos, MUNICIPALITY_YEAR)
    paths.processed_dir.mkdir(parents=True, exist_ok=True)
    circuits_all.to_parquet(paths.circuits_municipality, index=False)
    served.to_parquet(paths.served_municipalities, index=False)
    coverage: dict[str, Any] | None = None
    if paths.municipalities.exists():
        municipalities = load_municipalities(paths.municipalities, region.ibge_prefix)
        coverage = municipality_coverage(municipalities, circuits_all, served, SITE_MIN_UC)
    write_json(
        paths.report("municipios"),
        {"minimo_uc": SITE_MIN_UC, "por_distribuidora": evidence, "cobertura": coverage},
    )
    if coverage is None:
        typer.echo(
            "Lista do IBGE ausente: a cobertura ficou de fora. "
            "Rode `risco audit ibge-municipalities` e repita.",
            err=True,
        )
        raise typer.Exit(EXIT_SOURCE_ERROR)
    typer.echo(f"{coverage['municipios']} municípios: {coverage['por_classe']}")
