"""Etapa 1 da auditoria (desenho §5): interrupções por distribuidora, sem rede."""

import json
from collections.abc import Iterable
from dataclasses import asdict
from datetime import date
from pathlib import Path
from typing import Annotated, Any

import typer

from risco_energia_ce.audit_cli.app import EXIT_SOURCE_ERROR, app, logger, write_json
from risco_energia_ce.config import AUDIT_YEARS, DOWNLOADS_RECORD, PROJECT_ROOT, SOURCES_MANIFEST
from risco_energia_ce.errors import DataSchemaError, RiscoEnergiaError
from risco_energia_ce.ingestion.download import find_record, load_records
from risco_energia_ce.ingestion.interruptions import extract_distributor
from risco_energia_ce.normalization.feeder_keys import schema_with_feeder_key
from risco_energia_ce.normalization.schema_map import schema_for
from risco_energia_ce.normalization.trechos import build_events, build_feeder_events, build_trechos
from risco_energia_ce.profiling.columns import connect
from risco_energia_ce.region_paths import RegionPaths
from risco_energia_ce.regions import Distributor, Region, get_region
from risco_energia_ce.sources.manifest import load_manifest
from risco_energia_ce.validation.event_counts import count_tables
from risco_energia_ce.validation.interruption_profile import (
    agent_acronyms,
    cause_coverage,
    feeder_overlap,
    near_duplicates,
    publication_lag,
    schema_change,
    trechos_by_year,
)

LATEST_YEAR = AUDIT_YEARS[-1]
STRICT_ACRONYM_FROM = 2025  # anos em que a sigla de regions.py foi lida no arquivo


def selected_distributors(region: Region, slugs: list[str] | None) -> list[Distributor]:
    return [region.distributor(s) for s in slugs] if slugs else list(region.distributors)


def summary_row(payload: dict[str, Any]) -> dict[str, Any]:
    """Linha do resumo estadual a partir do relatório de interrupções de uma distribuidora."""
    pub = payload["publicacao"]
    return {
        "trechos_total": payload["trechos_total"],
        "ultimo_mes_com_volume": pub["ultimo_mes_com_volume"],
        "atraso_dias": pub["atraso_dias"],
        "causas_sem_grupo": sum(payload["causas"]["sem_grupo"].values()),
        "quase_duplicados": sum(m["excesso"] for m in payload["quase_duplicados"].values()),
        "codigo_repetido": sum(y["codigo_repetido"] for y in payload["por_ano"].values()),
    }


def state_summary(reports: Iterable[tuple[str, Path]]) -> dict[str, Any]:
    """Resumo do estado com todas as distribuidoras que já têm relatório em disco.

    Rodar o comando para uma só distribuidora não pode apagar as outras do resumo.
    """
    return {
        slug: summary_row(json.loads(path.read_text(encoding="utf-8")))
        for slug, path in reports
        if path.exists()
    }


def snapshot_date(year: int) -> date:
    """Data do retrato do arquivo do ano: o `last_modified` do catálogo no manifesto."""
    for source in load_manifest(SOURCES_MANIFEST).sources:
        if source.source_id != "aneel_interrupcoes":
            continue
        for r in source.resources:
            if r.name.endswith(f"{year}.parquet") and r.last_modified:
                return date.fromisoformat(r.last_modified[:10])
    raise DataSchemaError(f"Sem data do retrato de {year} em {SOURCES_MANIFEST}.")


def _distributor_interruptions(
    region: Region, d: Distributor, raw: dict[int, Path], snapshot: date
) -> dict[str, Any]:
    paths = RegionPaths(region).distributor(d.slug)
    con = connect()
    extracts: dict[str, Any] = {}
    for year in AUDIT_YEARS:
        counts = extract_distributor(con, raw[year], paths.extract(year), d.cnpj)
        acronyms = agent_acronyms(con, paths.extract(year))
        # A sigla só foi conferida em 2025 e 2026 (regions.py). Nos anos antigos houve
        # fusões e rebatizações (ex.: CPFL Santa Cruz, 2018): registra e avisa, sem parar.
        if acronyms != [d.agent_acronym]:
            message = (
                f"{d.slug} {year}: CNPJ {d.cnpj} trouxe as siglas {acronyms}, "
                f"esperada {d.agent_acronym!r}."
            )
            if year >= STRICT_ACRONYM_FROM:
                raise DataSchemaError(message)
            logger.warning("audit.interruptions.acronym %s", message)
        extracts[str(year)] = {**asdict(counts), "siglas": acronyms}
    trechos = build_trechos(
        con,
        [
            (schema_with_feeder_key(schema_for(y), d.feeder_key), paths.extract(y))
            for y in AUDIT_YEARS
        ],
        paths.trechos,
    )
    build_feeder_events(con, paths.trechos, paths.feeder_events)
    build_events(con, paths.trechos, paths.events)
    return {
        "distribuidora": d.slug,
        "sigla": d.agent_acronym,
        "cnpj": d.cnpj,
        "extracao": extracts,
        "trechos_total": trechos.rows_out,
        "contagens": count_tables(paths.trechos, paths.feeder_events, paths.events),
        "por_ano": trechos_by_year(con, paths.trechos),
        "esquema_2025_2026": schema_change(con, paths.extract(2025), paths.extract(2026)),
        "alimentadores_2025_2026": feeder_overlap(con, paths.trechos, 2025, 2026),
        "alimentadores_2018_2026": feeder_overlap(con, paths.trechos, 2018, 2026),
        "causas": cause_coverage(con, paths.trechos, (2025, 2026)),
        "quase_duplicados": near_duplicates(con, paths.trechos),
        "publicacao": publication_lag(con, paths.trechos, LATEST_YEAR, snapshot),
    }


@app.command("interruptions")
def interruptions_cmd(
    state: Annotated[str, typer.Option("--state")],
    distributor: Annotated[list[str] | None, typer.Option("--distributor")] = None,
) -> None:
    """Extrai 2018–2026 por CNPJ, monta trechos e eventos e grava o perfil por distribuidora."""
    region = get_region(state)
    region_paths = RegionPaths(region)
    try:
        records = load_records(DOWNLOADS_RECORD)
        raw = {
            y: PROJECT_ROOT / find_record(records, "aneel_interrupcoes", f"{y}.parquet").path
            for y in AUDIT_YEARS
        }
        snapshot = snapshot_date(LATEST_YEAR)
        for d in selected_distributors(region, distributor):
            payload = _distributor_interruptions(region, d, raw, snapshot)
            write_json(region_paths.distributor(d.slug).report("interrupcoes"), payload)
            pub = payload["publicacao"]
            typer.echo(
                f"{d.slug}: {payload['trechos_total']} trechos; último mês "
                f"{pub['ultimo_mes_com_volume']}, atraso {pub['atraso_dias']} dias"
            )
            logger.info(
                "audit.interruptions distributor=%s rows=%d", d.slug, payload["trechos_total"]
            )
    except RiscoEnergiaError as exc:
        typer.echo(f"Erro nas interrupções: {exc}", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR) from exc
    summary = state_summary(
        (d.slug, region_paths.distributor(d.slug).report("interrupcoes"))
        for d in region.distributors
    )
    write_json(region_paths.report("interrupcoes"), {"retrato_2026": str(snapshot), **summary})
