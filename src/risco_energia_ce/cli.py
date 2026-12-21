"""Entrada da linha de comando. Só orquestra; a lógica fica nos módulos de etapa."""

import hashlib
import io
import json
import logging
import shutil
import sys
from dataclasses import asdict, replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Annotated, Any

import httpx
import pandas as pd
import typer

from risco_energia_ce.audit_cli import app as audit_app
from risco_energia_ce.config import (
    BDGD_OPTIONAL_DATES,
    BDGD_REFERENCE_YEAR,
    BDGD_SELECTED_DATES,
    BENCHMARK_EVIDENCE,
    BENCHMARK_REPORT,
    CIRCUITS_GEO_PATH,
    CIRCUITS_PATH,
    CKAN_INTERRUPTIONS_DATASET,
    COLUMN_INVENTORY,
    CPC_RONI_DIR,
    DISK_BUDGET_BYTES,
    DISTRIBUTOR_CNPJ,
    DISTRIBUTOR_SLUG,
    DOWNLOADS_RECORD,
    ENSO_EVIDENCE,
    ENSO_REPORT,
    EVENT_COUNTS,
    EVENTS_PATH,
    EVENTS_REPORT,
    EXTRACT_COUNTS,
    FEEDER_EVENTS_PATH,
    FUNCEME_RAW_DIR,
    FUNCEME_SNAPSHOT_RECORD,
    GEO_EVIDENCE,
    GEO_REPORT,
    HISTORY_EVIDENCE,
    HISTORY_REPORT,
    HISTORY_YEARS,
    HOLDOUT_DAILY_REPORT,
    HOLDOUT_EVIDENCE,
    HOLDOUT_HORIZONS_REPORT,
    HOLDOUT_REPORT,
    HORIZONS_EVIDENCE,
    HORIZONS_REPORT,
    HULLS_PATH,
    INMET_PROBE_DAY,
    INMET_RAW_DIR,
    INTERIM_DIR,
    JOIN_AUDIT_PATH,
    JOIN_METRICS,
    JOIN_REPORT,
    LOCAL_UTC_OFFSET_HOURS,
    ONS_LOAD_DAILY_PATH,
    ONS_LOAD_RECORD,
    ONS_LOAD_YEARS,
    ONS_RAW_DIR,
    OUTLOOK_EVIDENCE,
    OUTLOOK_REFERENCE_YEARS,
    OUTLOOK_REPORT,
    OUTLOOK_TARGET_YEAR,
    PANEL_COUNTS,
    PANEL_PATH,
    PANEL_WINDOW,
    PCD_CATALOG,
    PCD_DAILY_DIR,
    PCD_REGISTRY,
    PCD_SENSORS,
    PCD_TEMP_DIR,
    PCD_TEMP_REGISTRY,
    PREVALENCE,
    PRODUCT_DIR,
    PRODUCT_LOCK,
    PRODUCT_LOCK_STALE_HOURS,
    PRODUCT_LOG_DIR,
    PRODUCT_PANEL,
    PRODUCT_RAW_DIR,
    PRODUCT_RUNS,
    PRODUCT_STATE,
    PRODUCT_TRECHOS,
    PRODUCT_YEARS,
    PROJECT_ROOT,
    PUBLICATION_DIR,
    RAIN_BUFFER_KM,
    RAIN_DAILY_PATH,
    RAIN_EVIDENCE,
    RAIN_FEATURES_COUNTS,
    RAIN_FEATURES_PATH,
    RAIN_MIN_COMPLETENESS,
    RAIN_NORMAL_YEARS,
    RAIN_REPORT,
    RAIN_STATIONS_PATH,
    RAIN_WINDOW,
    RAW_DIR,
    RELIABILITY_CIRCUITS_PATH,
    RELIABILITY_EVIDENCE,
    RELIABILITY_MUNICIPALITIES_PATH,
    RELIABILITY_MUNICIPALITY_PERIOD,
    RELIABILITY_PERIOD,
    RELIABILITY_REPORT,
    SCHEMA_REPORT,
    SITE_DIR,
    SITE_MIN_UC,
    SOURCES_MANIFEST,
    SOURCES_REPORT,
    STUDY_YEARS,
    TEMP_COUNTS,
    TEMP_DAILY_PATH,
    TRECHOS_HISTORY_PATH,
    TRECHOS_PATH,
    WEATHER_EVIDENCE,
    WEATHER_REPORT,
    WIND_BUFFER_KM,
    WIND_DAILY_PATH,
    WIND_FEATURES_COUNTS,
    WIND_FEATURES_PATH,
    WIND_REFERENCE_END,
    WIND_STATIONS_PATH,
    WIND_YEARS,
)
from risco_energia_ce.errors import (
    DataSchemaError,
    DiskBudgetError,
    RiscoEnergiaError,
    SnapshotRejectedError,
    SourceUnavailableError,
)
from risco_energia_ce.geo.granularity import run_geography
from risco_energia_ce.geo.station_coverage import (
    coverage_summary,
    load_hulls,
    nearest_station_distance,
)
from risco_energia_ce.ingestion.bdgd import build_circuit_table
from risco_energia_ce.ingestion.download import (
    FREE_SPACE_MARGIN_BYTES,
    check_budget,
    directory_size,
    download_file,
    find_record,
    load_records,
    plan_downloads,
    run_downloads,
    sha256_file,
)
from risco_energia_ce.ingestion.funceme_rain import counts_dict, parse_rain_zip, write_rain_tables
from risco_energia_ce.ingestion.funceme_temperature import parse_temperature
from risco_energia_ce.ingestion.funceme_wind import parse_wind, station_percentiles, wind_stations
from risco_energia_ce.ingestion.interruptions import ExtractCounts, extract_distributor
from risco_energia_ce.ingestion.ons_load import daily_load
from risco_energia_ce.matching.feeder_join import RULES, build_join_audit, join_metrics
from risco_energia_ce.model_cli import app as model_app
from risco_energia_ce.modeling.evaluation import evaluate_baselines
from risco_energia_ce.modeling.holdout import PRODUCT_MODELS, gate_f1
from risco_energia_ce.modeling.horizons import evaluate_horizons
from risco_energia_ce.modeling.panel import build_panel
from risco_energia_ce.modeling.protocol import HOLDOUT_MONTHS
from risco_energia_ce.modeling.rain_features import assign_postos, build_rain_features
from risco_energia_ce.modeling.wind_features import build_wind_features
from risco_energia_ce.normalization.schema_map import SCHEMAS, schema_for
from risco_energia_ce.normalization.trechos import (
    build_events,
    build_feeder_events,
    build_trechos,
)
from risco_energia_ce.product.region_product import product_connection
from risco_energia_ce.product.reliability import (
    circuit_sheet,
    municipality_sheet,
    state_profile,
    summarize,
)
from risco_energia_ce.product.season_outlook import build_outlook, municipal_quadra_hours
from risco_energia_ce.product.site_build import (
    SiteContent,
    SiteInputs,
    SiteSummary,
    assemble_site,
    site_circuits,
    write_site,
)
from risco_energia_ce.product.state_build import (
    ce_site_inputs,
    ce_snapshot,
    publish_ce,
    update_sp,
)
from risco_energia_ce.product.update import (
    SourceVersion,
    UpdateInProgressError,
    UpdateLock,
    YearState,
    append_run,
    bootstrap_state,
    catalog_versions,
    ensure_usable_snapshot,
    last_run,
    load_state,
    panel_end,
    plan_update,
    relative,
    replace_dir,
    save_state,
    superseded_files,
    version_filename,
)
from risco_energia_ce.product_cli import app as product_app
from risco_energia_ce.profiling.audit import YearInputs, run_schema_audit
from risco_energia_ce.profiling.columns import connect, parquet_relation
from risco_energia_ce.reporting.benchmark_report import render_benchmark_report
from risco_energia_ce.reporting.enso_report import render_enso_report
from risco_energia_ce.reporting.events_report import render_events_report
from risco_energia_ce.reporting.funceme_report import render_funceme_report
from risco_energia_ce.reporting.geo_report import render_geo_report
from risco_energia_ce.reporting.history_report import render_history_report
from risco_energia_ce.reporting.holdout_report import render_holdout_report
from risco_energia_ce.reporting.horizons_report import render_horizons_report
from risco_energia_ce.reporting.join_report import render_join_report
from risco_energia_ce.reporting.outlook_report import render_outlook_report
from risco_energia_ce.reporting.product_report import render_product_report
from risco_energia_ce.reporting.schema_report import inventory_json, render_schema_report
from risco_energia_ce.reporting.sources_report import (
    format_bytes,
    render_sources_report,
    total_bytes,
)
from risco_energia_ce.reporting.weather_report import render_weather_report
from risco_energia_ce.sources import ckan, funceme, funceme_pcd, inmet, ons
from risco_energia_ce.sources.cpc_roni import latest_roni_page, parse_roni_table
from risco_energia_ce.sources.discover import discover_sources
from risco_energia_ce.sources.http import make_client
from risco_energia_ce.sources.manifest import load_manifest, write_manifest
from risco_energia_ce.sources.models import Selection
from risco_energia_ce.validation.enso_context import (
    add_anomaly,
    build_enso_context,
    rain_by_period,
)
from risco_energia_ce.validation.enso_mechanisms import (
    build_mechanism_context,
    temperature_by_month,
)
from risco_energia_ce.validation.event_counts import count_tables
from risco_energia_ce.validation.history_audit import history_audit
from risco_energia_ce.validation.label_prevalence import label_prevalence
from risco_energia_ce.validation.rain_coverage import (
    check_reading_convention,
    completeness,
    ids_with_value_on,
    monthly_reporting,
    network_ids,
    rain_coverage,
    reporting_curve,
)

app = typer.Typer(no_args_is_help=True, help="risco-energia-ce: pipeline da Fase 0.")
logger = logging.getLogger("risco_energia_ce")

EXIT_SOURCE_ERROR = 2
EXIT_SITE_ERROR = 3

app.add_typer(audit_app, name="audit")
app.add_typer(model_app, name="model")
app.add_typer(product_app, name="product")


@app.callback()
def main(verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s level=%(levelname)s logger=%(name)s %(message)s",
    )
    # httpx loga cada requisição em INFO; os módulos do projeto já registram o essencial.
    logging.getLogger("httpx").setLevel(logging.WARNING)


@app.command("discover-sources")
def discover_sources_cmd(
    out: Annotated[Path, typer.Option(help="Caminho do manifesto YAML.")] = SOURCES_MANIFEST,
    report: Annotated[Path, typer.Option(help="Caminho do relatório.")] = SOURCES_REPORT,
) -> None:
    """F0.1: consulta os catálogos da ANEEL e gera o manifesto, sem baixar dados."""
    try:
        with make_client() as client:
            manifest = discover_sources(
                client, STUDY_YEARS, BDGD_SELECTED_DATES, BDGD_OPTIONAL_DATES, HISTORY_YEARS
            )
    except RiscoEnergiaError as exc:
        logger.error("discover_sources.failed error=%s", exc)
        typer.echo(f"Erro ao consultar as fontes: {exc}", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR) from exc

    write_manifest(manifest, out)
    free = shutil.disk_usage(PROJECT_ROOT).free
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(render_sources_report(manifest, free), encoding="utf-8", newline="\n")

    selected, _ = total_bytes(manifest, {Selection.SELECTED})
    with_optional, _ = total_bytes(manifest, {Selection.SELECTED, Selection.OPTIONAL})
    typer.echo(f"Manifesto: {out}")
    typer.echo(f"Relatório: {report}")
    typer.echo(
        f"Download selecionado: {format_bytes(selected)}; com opcionais: "
        f"{format_bytes(with_optional)}; orçamento: {format_bytes(manifest.disk_budget_bytes)}"
    )


@app.command("download")
def download_cmd(
    include_optional: Annotated[
        bool, typer.Option(help="Inclui recursos marcados como opcionais.")
    ] = False,
    source: Annotated[
        list[str] | None, typer.Option(help="Restringe a um source_id (repetível).")
    ] = None,
    dry_run: Annotated[bool, typer.Option(help="Só mostra o plano.")] = False,
) -> None:
    """F0.2: baixa os recursos selecionados no manifesto, com retomada e sha256."""
    selections = {Selection.SELECTED}
    if include_optional:
        selections.add(Selection.OPTIONAL)
    try:
        manifest = load_manifest(SOURCES_MANIFEST)
        planned = plan_downloads(manifest, RAW_DIR, selections, set(source) if source else None)
        free = shutil.disk_usage(PROJECT_ROOT).free
        needed = check_budget(planned, RAW_DIR, manifest.disk_budget_bytes, free)
        for plan in planned:
            typer.echo(f"  {format_bytes(plan.resource.size_bytes):>10}  {plan.dest}")
        typer.echo(f"Faltam baixar {format_bytes(needed)} ({len(planned)} arquivos).")
        if dry_run:
            return
        with make_client() as client:
            records = run_downloads(client, planned, PROJECT_ROOT, DOWNLOADS_RECORD)
    except RiscoEnergiaError as exc:
        logger.error("download.failed error=%s", exc)
        typer.echo(f"Erro no download: {exc}", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR) from exc
    typer.echo(f"{len(records)} arquivos conferidos. Registro: {DOWNLOADS_RECORD}")


def _interim_path(year: int) -> Path:
    return INTERIM_DIR / f"interrupcoes_{DISTRIBUTOR_SLUG}_{year}.parquet"


@app.command("extract-interruptions")
def extract_interruptions_cmd() -> None:
    """F0.2: extrai a Enel CE de cada arquivo anual (filtro por CNPJ, sem duplicatas exatas)."""
    try:
        records = load_records(DOWNLOADS_RECORD)
        con = connect()
        counts: dict[str, dict[str, int]] = {}
        for year in STUDY_YEARS:
            record = find_record(records, "aneel_interrupcoes", f"{year}.parquet")
            result = extract_distributor(
                con, PROJECT_ROOT / record.path, _interim_path(year), DISTRIBUTOR_CNPJ
            )
            counts[str(year)] = asdict(result)
            typer.echo(f"{year}: {result}")
    except RiscoEnergiaError as exc:
        logger.error("extract.failed error=%s", exc)
        typer.echo(f"Erro na extração: {exc}", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR) from exc
    EXTRACT_COUNTS.parent.mkdir(parents=True, exist_ok=True)
    EXTRACT_COUNTS.write_text(
        json.dumps({"distributor_cnpj": DISTRIBUTOR_CNPJ, "years": counts}, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    typer.echo(f"Contagens: {EXTRACT_COUNTS}")


@app.command("build-history")
def build_history_cmd() -> None:
    """D-015: extrai 2018–2024 da Enel CE, monta os trechos do histórico e audita os anos."""
    try:
        records = load_records(DOWNLOADS_RECORD)
        con = connect()
        counts: dict[str, dict[str, int]] = {}
        for year in HISTORY_YEARS:
            record = find_record(records, "aneel_interrupcoes", f"{year}.parquet")
            result = extract_distributor(
                con, PROJECT_ROOT / record.path, _interim_path(year), DISTRIBUTOR_CNPJ
            )
            counts[str(year)] = asdict(result)
            typer.echo(f"{year}: {result}")
        sources = [(schema_for(year), _interim_path(year)) for year in HISTORY_YEARS]
        trechos = build_trechos(con, sources, TRECHOS_HISTORY_PATH)
        if not TRECHOS_PATH.exists():
            raise DataSchemaError(f"{TRECHOS_PATH} ausente: rode `risco build-events`.")
        audit = history_audit(con, [TRECHOS_HISTORY_PATH, TRECHOS_PATH], CIRCUITS_PATH, counts)
    except RiscoEnergiaError as exc:
        logger.error("history.failed error=%s", exc)
        typer.echo(f"Erro no histórico: {exc}", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR) from exc
    HISTORY_EVIDENCE.write_text(
        json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    HISTORY_REPORT.write_text(render_history_report(audit), encoding="utf-8", newline="\n")
    typer.echo(f"Trechos do histórico: {trechos.rows_out}. Relatório: {HISTORY_REPORT}")


@app.command("build-events")
def build_events_cmd() -> None:
    """F0.3: tabela unificada de trechos, eventos e eventos-alimentador, com contagens."""
    try:
        con = connect()
        sources = [(SCHEMAS[year], _interim_path(year)) for year in STUDY_YEARS]
        for _, path in sources:
            if not path.exists():
                raise DataSchemaError(f"{path} ausente: rode `risco extract-interruptions`.")
        trechos = build_trechos(con, sources, TRECHOS_PATH)
        n_feeder_events = build_feeder_events(con, TRECHOS_PATH, FEEDER_EVENTS_PATH)
        n_events = build_events(con, TRECHOS_PATH, EVENTS_PATH)
        counts = count_tables(TRECHOS_PATH, FEEDER_EVENTS_PATH, EVENTS_PATH)
    except RiscoEnergiaError as exc:
        logger.error("build_events.failed error=%s", exc)
        typer.echo(f"Erro ao montar eventos: {exc}", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR) from exc
    EVENT_COUNTS.write_text(
        json.dumps(counts, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    EVENTS_REPORT.write_text(render_events_report(counts), encoding="utf-8", newline="\n")
    typer.echo(
        f"Trechos: {trechos.rows_out}; eventos: {n_events}; eventos-alimentador: {n_feeder_events}"
    )
    typer.echo(f"Contagens: {EVENT_COUNTS}")
    typer.echo(f"Relatório: {EVENTS_REPORT}")


@app.command("match-bdgd")
def match_bdgd_cmd() -> None:
    """F0.4: junção trecho × circuito (CTMT) da BDGD, com audit e métricas."""
    try:
        if not TRECHOS_PATH.exists():
            raise DataSchemaError(f"{TRECHOS_PATH} ausente: rode `risco build-events`.")
        records = load_records(DOWNLOADS_RECORD)
        bdgd_record = find_record(records, "aneel_bdgd_enel_ce", BDGD_SELECTED_DATES[0])
        n_circuits = build_circuit_table(PROJECT_ROOT / bdgd_record.path, CIRCUITS_PATH)
        per_rule = build_join_audit(
            connect(), TRECHOS_PATH, CIRCUITS_PATH, JOIN_AUDIT_PATH, BDGD_REFERENCE_YEAR
        )
        metrics = join_metrics(JOIN_AUDIT_PATH)
    except RiscoEnergiaError as exc:
        logger.error("match_bdgd.failed error=%s", exc)
        typer.echo(f"Erro na junção: {exc}", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR) from exc
    payload = {
        "bdgd": {
            "arquivo": bdgd_record.name,
            "sha256": bdgd_record.sha256,
            "ano_referencia": BDGD_REFERENCE_YEAR,
            "circuitos": n_circuits,
        },
        "regras": [
            {
                "id": rule.rule_id,
                "descricao": rule.description,
                "evidencia": rule.evidence.value,
                **per_rule[rule.rule_id],
            }
            for rule in RULES
        ],
        **metrics,
    }
    JOIN_METRICS.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    JOIN_REPORT.write_text(render_join_report(payload), encoding="utf-8", newline="\n")
    typer.echo(f"Audit: {JOIN_AUDIT_PATH}")
    typer.echo(f"Métricas: {JOIN_METRICS}")
    typer.echo(f"Relatório: {JOIN_REPORT}")


@app.command("geo-granularity")
def geo_granularity_cmd() -> None:
    """F0.5: geometria dos circuitos, sobreposições e classificação de granularidade."""
    try:
        if not JOIN_METRICS.exists():
            raise DataSchemaError(f"{JOIN_METRICS} ausente: rode `risco match-bdgd`.")
        records = load_records(DOWNLOADS_RECORD)
        bdgd_record = find_record(records, "aneel_bdgd_enel_ce", BDGD_SELECTED_DATES[0])
        join_total = json.loads(JOIN_METRICS.read_text(encoding="utf-8"))["total"]["registros"]
        evidence = run_geography(
            PROJECT_ROOT / bdgd_record.path,
            TRECHOS_PATH,
            FEEDER_EVENTS_PATH,
            join_total,
            CIRCUITS_GEO_PATH,
            HULLS_PATH,
        )
    except RiscoEnergiaError as exc:
        logger.error("geo.failed error=%s", exc)
        typer.echo(f"Erro na geografia: {exc}", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR) from exc
    GEO_EVIDENCE.write_text(
        json.dumps(evidence, ensure_ascii=False, indent=2, default=str) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    GEO_REPORT.write_text(render_geo_report(evidence), encoding="utf-8", newline="\n")
    for level in evidence["classificacao"]:
        typer.echo(f"{level['nivel']}: {level['classe']}")
    typer.echo(f"Relatório: {GEO_REPORT}")


@app.command("label-prevalence")
def label_prevalence_cmd() -> None:
    """F0.6: prevalência de rótulos candidatos por unidade-dia (descritivo, sem modelo)."""
    for path in (TRECHOS_PATH, JOIN_AUDIT_PATH, CIRCUITS_PATH):
        if not path.exists():
            typer.echo(f"{path} ausente: rode as etapas anteriores.", err=True)
            raise typer.Exit(EXIT_SOURCE_ERROR)
    result = label_prevalence(TRECHOS_PATH, JOIN_AUDIT_PATH, CIRCUITS_PATH)
    PREVALENCE.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    typer.echo(f"Prevalência: {PREVALENCE}")


@app.command("weather-inventory")
def weather_inventory_cmd() -> None:
    """C2: catálogo de estações do INMET, sondagem das rotas e cobertura por circuito."""
    for path in (HULLS_PATH, CIRCUITS_GEO_PATH):
        if not path.exists():
            typer.echo(f"{path} ausente: rode `risco geo-granularity`.", err=True)
            raise typer.Exit(EXIT_SOURCE_ERROR)
    previous = (
        json.loads(WEATHER_EVIDENCE.read_text(encoding="utf-8"))
        if WEATHER_EVIDENCE.exists()
        else None
    )
    try:
        with make_client() as client:
            catalogs = []
            for kind in inmet.STATION_CATALOGS:
                try:
                    catalogs.append(inmet.fetch_station_catalog(client, kind, INMET_RAW_DIR))
                except SourceUnavailableError as exc:
                    logger.warning("weather.catalog_fallback kind=%s error=%s", kind, exc)
                    catalogs.append(inmet.load_cached_catalog(kind, INMET_RAW_DIR, previous))
            stations = pd.DataFrame([row for c in catalogs for row in inmet.parse_stations(c)])
            ce = stations[stations["uf"] == "CE"]
            operating_ce = ce[ce["situacao"] == "Operante"]
            probe_code = str(operating_ce["codigo"].iloc[0]) if len(operating_ce) else "A325"
            probes = [
                inmet.probe(
                    client, "Portal de dados históricos", inmet.INMET_PORTAL_HISTORICAL_URL
                ),
                inmet.probe(
                    client,
                    f"Observações da estação {probe_code} em {INMET_PROBE_DAY}",
                    f"{inmet.INMET_API_URL}/estacao/{INMET_PROBE_DAY}/{INMET_PROBE_DAY}/{probe_code}",
                ),
                *(inmet.probe(client, name, url) for name, url in inmet.OTHER_PROBES),
            ]
    except RiscoEnergiaError as exc:
        logger.error("weather.failed error=%s", exc)
        typer.echo(f"Erro no inventário meteorológico: {exc}", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR) from exc

    hulls = load_hulls(HULLS_PATH)
    ucs = pd.read_parquet(CIRCUITS_GEO_PATH, columns=["CTMT", "uc_total"])
    scenarios = {
        "Todas as listadas (qualquer situação)": stations,
        "Só 'Operante'": stations[stations["situacao"] == "Operante"],
    }
    coverage: dict[str, dict[str, Any]] = {
        name: {
            "estacoes": len(st),
            "resumo": coverage_summary(nearest_station_distance(hulls, st), ucs),
        }
        for name, st in scenarios.items()
    }
    payload = {
        "catalogos": [inmet.catalog_record(c) for c in catalogs],
        "sondagens": [p.__dict__ for p in probes],
        "estacoes_ce": ce.sort_values(["tipo", "codigo"]).to_dict(orient="records"),
        "cobertura": coverage,
    }
    WEATHER_EVIDENCE.write_text(inmet.dumps(payload), encoding="utf-8", newline="\n")
    WEATHER_REPORT.write_text(render_weather_report(payload), encoding="utf-8", newline="\n")
    for name, sc in coverage.items():
        median_km = sc["resumo"]["dist_km"].get("p50", float("nan"))
        typer.echo(f"{name}: mediana {median_km:.1f} km")
    typer.echo(f"Relatório: {WEATHER_REPORT}")


@app.command("funceme-download")
def funceme_download_cmd(
    refresh: Annotated[
        bool, typer.Option(help="Baixar um retrato novo mesmo com um válido em disco.")
    ] = False,
) -> None:
    """C2: descobre e baixa o retrato da chuva diária dos postos da FUNCEME."""
    try:
        if not refresh and FUNCEME_SNAPSHOT_RECORD.exists():
            snapshot = funceme.load_snapshot_record(FUNCEME_SNAPSHOT_RECORD)
            funceme.verify_snapshot(snapshot, PROJECT_ROOT)
            typer.echo(f"Retrato em disco confere ({snapshot.acesso}); use --refresh para outro.")
            return
        with make_client() as client:
            url, script = funceme.discover_rain_zip_url(client)
            snapshot = funceme.download_rain_snapshot(
                client, url, script, FUNCEME_RAW_DIR, PROJECT_ROOT
            )
    except RiscoEnergiaError as exc:
        logger.error("funceme.download_failed error=%s", exc)
        typer.echo(f"Erro ao obter a chuva da FUNCEME: {exc}", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR) from exc
    funceme.write_snapshot_record(FUNCEME_SNAPSHOT_RECORD, snapshot)
    typer.echo(f"Retrato: {snapshot.arquivo} ({snapshot.bytes} bytes, sha256 {snapshot.sha256})")


@app.command("funceme-rain")
def funceme_rain_cmd() -> None:
    """C2: lê o retrato da FUNCEME, mede completude, cobertura e disponibilidade."""
    for path in (HULLS_PATH, CIRCUITS_GEO_PATH):
        if not path.exists():
            typer.echo(f"{path} ausente: rode `risco geo-granularity`.", err=True)
            raise typer.Exit(EXIT_SOURCE_ERROR)
    try:
        snapshot = funceme.load_snapshot_record(FUNCEME_SNAPSHOT_RECORD)
        tables = parse_rain_zip(funceme.verify_snapshot(snapshot, PROJECT_ROOT))
    except RiscoEnergiaError as exc:
        logger.error("funceme.rain_failed error=%s", exc)
        typer.echo(f"Erro na chuva da FUNCEME: {exc}", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR) from exc
    write_rain_tables(tables, RAIN_DAILY_PATH, RAIN_STATIONS_PATH)

    start, end = (date.fromisoformat(d) for d in RAIN_WINDOW)
    accessed = datetime.fromisoformat(snapshot.acesso.replace("Z", "+00:00"))
    snapshot_day = (accessed + timedelta(hours=LOCAL_UTC_OFFSET_HOURS)).date()
    compl = completeness(tables.daily, start, end)
    network = network_ids(tables.stations, compl, RAIN_MIN_COMPLETENESS)
    in_network = tables.stations[tables.stations["posto_id"].isin(network)]
    hulls = load_hulls(HULLS_PATH)
    ucs = pd.read_parquet(CIRCUITS_GEO_PATH, columns=["CTMT", "uc_total"])
    inmet_ref = None
    if WEATHER_EVIDENCE.exists():
        inmet_cov = json.loads(WEATHER_EVIDENCE.read_text(encoding="utf-8"))["cobertura"]
        inmet_ref = {"INMET, só 'Operante'": inmet_cov["Só 'Operante'"]}
    scenarios = {
        f"Postos com completude ≥ {RAIN_MIN_COMPLETENESS:.0%} no período": network,
        "Postos com ao menos um dia válido no período": compl.loc[
            compl["completude"] > 0, "posto_id"
        ],
        # Limite inferior do que estaria disponível no `as_of` da meia-noite seguinte.
        "Postos que já tinham o dia do retrato": ids_with_value_on(tables.daily, snapshot_day),
    }
    coverage = rain_coverage(tables.stations, scenarios, hulls, ucs)
    payload: dict[str, Any] = {
        "retrato": asdict(snapshot),
        "dia_do_retrato": snapshot_day.isoformat(),
        "contagens": counts_dict(tables.counts),
        "periodo": {"inicio": start.isoformat(), "fim_exclusivo": end.isoformat()},
        "completude_minima": RAIN_MIN_COMPLETENESS,
        "postos_por_completude": {
            "dias_periodo": (end - start).days,
            "algum": int((compl["completude"] > 0).sum()),
            **{str(k): int((compl["completude"] >= k / 100).sum()) for k in (50, 90, 99)},
        },
        "fortaleza_na_rede": int((in_network["municipio"] == "Fortaleza").sum()),
        # Até o fim do mês do retrato, para ver também os meses depois do período.
        "por_mes": monthly_reporting(
            tables.daily, start, (snapshot_day.replace(day=1) + timedelta(days=32)).replace(day=1)
        ),
        "convencao": check_reading_convention(tables.daily, tables.stations),
        "cobertura": coverage,
        "inmet_referencia": inmet_ref,
        "disponibilidade": reporting_curve(tables.daily, network, snapshot_day),
    }
    RAIN_EVIDENCE.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, default=str) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    RAIN_REPORT.write_text(render_funceme_report(payload), encoding="utf-8", newline="\n")
    for name, sc in coverage.items():
        typer.echo(
            f"{name}: {sc['postos']} postos, mediana {sc['resumo']['dist_km']['p50']:.1f} km"
        )
    typer.echo(f"Relatório: {RAIN_REPORT}")


@app.command("build-panel")
def build_panel_cmd() -> None:
    """Fase 1: painel circuito-dia com rótulos e variáveis dos dois regimes."""
    for path in (TRECHOS_PATH, CIRCUITS_PATH, CIRCUITS_GEO_PATH, PREVALENCE):
        if not path.exists():
            typer.echo(f"{path} ausente: rode as etapas da Fase 0.", err=True)
            raise typer.Exit(EXIT_SOURCE_ERROR)
    start, end = (date.fromisoformat(d) for d in PANEL_WINDOW)
    try:
        # Histórico 2018–2024 (D-015) junto com 2025–2026, quando existir.
        trechos = (
            [TRECHOS_HISTORY_PATH, TRECHOS_PATH]
            if TRECHOS_HISTORY_PATH.exists()
            else [TRECHOS_PATH]
        )
        counts = build_panel(
            connect(), trechos, CIRCUITS_PATH, CIRCUITS_GEO_PATH, PANEL_PATH, start, end
        )
        counts["fontes"] = [p.name for p in trechos]
        # Os positivos precisam bater com a F0.6, calculada por outro caminho.
        f06 = json.loads(PREVALENCE.read_text(encoding="utf-8"))["circuito_dia"]
        expected = {
            "2025": f06["2025"]["positivos_por_limiar"],
            "2026": f06["2026_jan_set"]["positivos_por_limiar"],
        }
        for year, thresholds in expected.items():
            got = counts["por_ano"][year]
            if (got["positivos_k100"], got["positivos_k1000"]) != (
                thresholds["100"]["positivos"],
                thresholds["1000"]["positivos"],
            ):
                raise DataSchemaError(f"Positivos de {year} não batem com a F0.6: {got}")
    except RiscoEnergiaError as exc:
        logger.error("panel.failed error=%s", exc)
        typer.echo(f"Erro no painel: {exc}", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR) from exc
    counts["confere_com_f0_6"] = True
    PANEL_COUNTS.write_text(
        json.dumps(counts, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    typer.echo(f"Painel: {PANEL_PATH} ({counts['linhas']} linhas)")


@app.command("build-rain-features")
def build_rain_features_cmd() -> None:
    """Fase 1: variáveis de chuva da FUNCEME por circuito-dia (redes operacional e oráculo)."""
    for path in (PANEL_PATH, RAIN_DAILY_PATH, RAIN_STATIONS_PATH, HULLS_PATH):
        if not path.exists():
            typer.echo(f"{path} ausente: rode `build-panel` e `funceme-rain`.", err=True)
            raise typer.Exit(EXIT_SOURCE_ERROR)
    start, end = (date.fromisoformat(d) for d in PANEL_WINDOW)
    snapshot = funceme.load_snapshot_record(FUNCEME_SNAPSHOT_RECORD)
    accessed = datetime.fromisoformat(snapshot.acesso.replace("Z", "+00:00"))
    snapshot_day = (accessed + timedelta(hours=LOCAL_UTC_OFFSET_HOURS)).date()
    daily = pd.read_parquet(RAIN_DAILY_PATH)
    stations = pd.read_parquet(RAIN_STATIONS_PATH)
    located = stations[stations["coordenada_valida"]]
    with_data = completeness(daily, start, end)
    oracle_ids = set(with_data.loc[with_data["completude"] > 0, "posto_id"])
    fast_ids = set(ids_with_value_on(daily, snapshot_day))
    hulls = load_hulls(HULLS_PATH)
    assignments = {
        "op": assign_postos(hulls, located[located["posto_id"].isin(fast_ids)], RAIN_BUFFER_KM),
        "or": assign_postos(hulls, located[located["posto_id"].isin(oracle_ids)], RAIN_BUFFER_KM),
    }
    counts = build_rain_features(
        connect(), PANEL_PATH, RAIN_DAILY_PATH, assignments, RAIN_FEATURES_PATH, start, end
    )
    counts["rede_operacional"] = f"postos com o dia {snapshot_day} publicado no retrato"
    counts["buffer_km"] = RAIN_BUFFER_KM
    RAIN_FEATURES_COUNTS.write_text(
        json.dumps(counts, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    for name, a in counts["atribuicao"].items():
        typer.echo(
            f"rede {name}: {a['postos']} postos, mediana de "
            f"{a['postos_por_circuito_mediana']:.0f} por circuito"
        )
    typer.echo(f"Variáveis: {RAIN_FEATURES_PATH}")


@app.command("funceme-wind-download")
def funceme_wind_download_cmd(
    refresh_catalog: Annotated[
        bool, typer.Option(help="Baixar o catálogo de estações de novo.")
    ] = False,
) -> None:
    """D-016: coleta o vento diário das PCDs automáticas do CE (retomável, por semestre)."""
    try:
        with make_client() as client:
            if refresh_catalog or not PCD_CATALOG.exists():
                items = funceme_pcd.fetch_catalog(client, PCD_CATALOG)
            else:
                items = json.loads(PCD_CATALOG.read_text(encoding="utf-8"))["data"]["list"]
            stations = funceme_pcd.ce_automatic_stations(items, min(WIND_YEARS))
            sensors: dict[str, list[str]] = (
                json.loads(PCD_SENSORS.read_text(encoding="utf-8")) if PCD_SENSORS.exists() else {}
            )
            for station in stations:
                if station not in sensors:
                    sensors[station] = funceme_pcd.fetch_station_sensors(client, station)
                    PCD_SENSORS.write_text(json.dumps(sensors), encoding="utf-8", newline="\n")
            done = funceme_pcd.valid_files(PCD_REGISTRY)
            tasks = funceme_pcd.plan_tasks({s: sensors[s] for s in stations}, WIND_YEARS, done)
            typer.echo(
                f"{len(stations)} estações; {len(done)} respostas válidas; {len(tasks)} pendentes"
            )
            ok = funceme_pcd.run_tasks(client, tasks, PCD_DAILY_DIR, PCD_REGISTRY)
    except RiscoEnergiaError as exc:
        logger.error("wind.download_failed error=%s", exc)
        typer.echo(f"Erro ao baixar o vento: {exc}", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR) from exc
    typer.echo(f"Válidas nesta execução: {ok} de {len(tasks)}. Registro: {PCD_REGISTRY}")


@app.command("funceme-temp-download")
def funceme_temp_download_cmd() -> None:
    """D-029: coleta a temperatura do ar diária (média e máxima) das mesmas PCDs do vento."""
    if not PCD_CATALOG.exists() or not PCD_SENSORS.exists():
        typer.echo("Catálogo ou sensores ausentes: rode `funceme-wind-download`.", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR)
    items = json.loads(PCD_CATALOG.read_text(encoding="utf-8"))["data"]["list"]
    stations = funceme_pcd.ce_automatic_stations(items, min(WIND_YEARS))
    sensors: dict[str, list[str]] = json.loads(PCD_SENSORS.read_text(encoding="utf-8"))
    done = funceme_pcd.valid_files(PCD_TEMP_REGISTRY)
    tasks = funceme_pcd.plan_tasks(
        {s: sensors[s] for s in stations if s in sensors},
        WIND_YEARS,
        done,
        wanted=funceme_pcd.TEMPERATURE_SENSORS,
    )
    typer.echo(f"{len(stations)} estações; {len(done)} respostas válidas; {len(tasks)} pendentes")
    try:
        with make_client() as client:
            ok = funceme_pcd.run_tasks(client, tasks, PCD_TEMP_DIR, PCD_TEMP_REGISTRY)
    except RiscoEnergiaError as exc:
        typer.echo(f"Erro ao baixar a temperatura: {exc}", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR) from exc
    typer.echo(f"Válidas nesta execução: {ok} de {len(tasks)}. Registro: {PCD_TEMP_REGISTRY}")


@app.command("ons-load-download")
def ons_load_download_cmd() -> None:
    """D-032: baixa a curva de carga horária do ONS (2019–2026), com URL e sha256."""
    try:
        with make_client() as client:
            resources = ons.package_resources(client, ons.LOAD_DATASET)
            urls = ons.yearly_parquet(resources, ONS_LOAD_YEARS)
            records = ons.download_years(client, urls, ONS_RAW_DIR)
    except RiscoEnergiaError as exc:
        typer.echo(f"Erro no ONS: {exc}", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR) from exc
    payload = {"conjunto": ons.LOAD_DATASET, "licenca": "CC-BY (ONS)", "arquivos": records}
    ONS_LOAD_RECORD.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    total = sum(int(str(r["bytes"])) for r in records)
    typer.echo(f"{len(records)} arquivos, {total / 1e6:.1f} MB em {ONS_RAW_DIR}")


@app.command("build-ons-load")
def build_ons_load_cmd() -> None:
    """D-032: pico diário de carga do subsistema Nordeste a partir da curva horária do ONS."""
    paths = sorted(ONS_RAW_DIR.glob("CURVA_CARGA_*.parquet"))
    try:
        daily, counts = daily_load(paths)
    except RiscoEnergiaError as exc:
        typer.echo(f"Erro na carga: {exc}", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR) from exc
    ONS_LOAD_DAILY_PATH.parent.mkdir(parents=True, exist_ok=True)
    daily.to_parquet(ONS_LOAD_DAILY_PATH, index=False)
    typer.echo(f"{counts['dias_mantidos']} dias ({counts}). {ONS_LOAD_DAILY_PATH}")


@app.command("build-temperature")
def build_temperature_cmd() -> None:
    """D-029: temperatura do ar diária (média e máxima) por estação, com contagens."""
    try:
        daily, counts = parse_temperature(PCD_TEMP_DIR, PCD_TEMP_REGISTRY)
    except RiscoEnergiaError as exc:
        typer.echo(f"Erro na temperatura: {exc}", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR) from exc
    TEMP_DAILY_PATH.parent.mkdir(parents=True, exist_ok=True)
    daily.to_parquet(TEMP_DAILY_PATH, index=False)
    TEMP_COUNTS.write_text(
        json.dumps(asdict(counts), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    typer.echo(
        f"{counts.estacoes_com_valor} estações, {counts.estacao_dias} estação-dias; "
        f"mantidos {counts.mantidos} de {counts.valores_lidos} valores. {TEMP_DAILY_PATH}"
    )


@app.command("build-wind-features")
def build_wind_features_cmd() -> None:
    """D-016: vento diário por estação, percentis na própria estação e variáveis por circuito."""
    for path in (PANEL_PATH, PCD_CATALOG, PCD_REGISTRY, HULLS_PATH):
        if not path.exists():
            typer.echo(f"{path} ausente: rode `build-panel` e `funceme-wind-download`.", err=True)
            raise typer.Exit(EXIT_SOURCE_ERROR)
    try:
        daily, parse_counts = parse_wind(PCD_DAILY_DIR, PCD_REGISTRY)
    except RiscoEnergiaError as exc:
        typer.echo(f"Erro no vento: {exc}", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR) from exc
    stations = wind_stations(PCD_CATALOG, set(daily["estacao_id"]))
    daily.to_parquet(WIND_DAILY_PATH, index=False)
    stations.to_parquet(WIND_STATIONS_PATH, index=False)
    pct = station_percentiles(daily, WIND_REFERENCE_END)
    with_ref = set(pct.loc[pct["vento_pct"].notna(), "estacao_id"])
    located = stations[stations["estacao_id"].isin(with_ref) & stations["lat"].notna()]
    assignment = assign_postos(
        load_hulls(HULLS_PATH),
        located.rename(columns={"estacao_id": "posto_id"}),
        WIND_BUFFER_KM,
    )
    counts = build_wind_features(connect(), PANEL_PATH, pct, assignment, WIND_FEATURES_PATH)
    counts["leitura"] = asdict(parse_counts)
    counts["estacoes_com_referencia"] = len(with_ref)
    counts["estacoes_por_ano"] = {
        str(y): int(n)
        for y, n in daily.assign(ano=pd.to_datetime(daily["data"]).dt.year)
        .groupby("ano")["estacao_id"]
        .nunique()
        .items()
    }
    counts["referencia_do_percentil"] = f"dias antes de {WIND_REFERENCE_END}"
    counts["buffer_km"] = WIND_BUFFER_KM
    WIND_FEATURES_COUNTS.write_text(
        json.dumps(counts, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    typer.echo(
        f"Estações com vento: {parse_counts.estacoes_com_valor}; com referência: {len(with_ref)}; "
        f"circuito-dias com vento de D−1: {counts['linhas_com_vento_d1']} de {counts['linhas']}"
    )


def _with_weather(panel: pd.DataFrame) -> pd.DataFrame:
    """Junta chuva e vento ao painel diário, quando existirem (R1/R2 e V1/V2 dependem deles)."""
    if RAIN_FEATURES_PATH.exists():
        rain = pd.read_parquet(RAIN_FEATURES_PATH)
        # one_to_one: a junção não pode multiplicar linhas do painel.
        panel = panel.merge(rain, on=["alimentador", "dia"], how="left", validate="one_to_one")
    else:
        typer.echo("Sem variáveis de chuva: rode `risco build-rain-features` para R1 e R2.")
    if WIND_FEATURES_PATH.exists():
        wind = pd.read_parquet(WIND_FEATURES_PATH)
        panel = panel.merge(wind, on=["alimentador", "dia"], how="left", validate="one_to_one")
    else:
        typer.echo("Sem variáveis de vento: rode `risco build-wind-features` para V1 e V2.")
    return panel


@app.command("benchmark")
def benchmark_cmd(
    bootstrap_reps: Annotated[int, typer.Option(help="Reamostragens do bootstrap.")] = 200,
    ml: Annotated[
        bool, typer.Option(help="Inclui regressão logística e LightGBM (mais lento).")
    ] = False,
) -> None:
    """Fase 1: modelos de referência na validação (jan–jun/2026). O holdout fica trancado."""
    if not PANEL_PATH.exists() or not PANEL_COUNTS.exists():
        typer.echo("Painel ausente: rode `risco build-panel`.", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR)
    panel = _with_weather(pd.read_parquet(PANEL_PATH))
    result = evaluate_baselines(panel, bootstrap_reps=bootstrap_reps, ml=ml)
    counts = json.loads(PANEL_COUNTS.read_text(encoding="utf-8"))
    BENCHMARK_EVIDENCE.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    BENCHMARK_REPORT.write_text(
        render_benchmark_report(counts, result), encoding="utf-8", newline="\n"
    )
    for key, res in result["resultados"].items():
        pr = {b: round(m["pr_auc"], 4) for b, m in res["validacao"].items()}
        typer.echo(f"{key}: PR-AUC {pr}")
    typer.echo(f"Relatório: {BENCHMARK_REPORT}")


@app.command("benchmark-horizons")
def benchmark_horizons_cmd(
    bootstrap_reps: Annotated[int, typer.Option(help="Reamostragens do bootstrap.")] = 200,
    ml: Annotated[
        bool, typer.Option(help="Inclui o LightGBM por janela (J1, §6.1; mais lento).")
    ] = False,
) -> None:
    """Fase 1: horizontes do produto (semana e mês) na validação. O holdout fica trancado."""
    if not PANEL_PATH.exists():
        typer.echo("Painel ausente: rode `risco build-panel`.", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR)
    result = evaluate_horizons(
        pd.read_parquet(PANEL_PATH), bootstrap_reps=bootstrap_reps, with_ml=ml
    )
    HORIZONS_EVIDENCE.write_text(
        json.dumps(result, ensure_ascii=False, indent=2, default=str) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    HORIZONS_REPORT.write_text(render_horizons_report(result), encoding="utf-8", newline="\n")
    for key, res in result["resultados"].items():
        shown = [m for m in ("H4", "J1") if m in res["validacao"]]
        typer.echo(
            f"{key}: "
            + "; ".join(
                f"{m} Brier skill {res['validacao'][m]['brier_skill_vs_B0']:.3f}, "
                f"ECE {res['validacao'][m]['ece']:.4f}"
                for m in shown
            )
        )
    typer.echo(f"Relatório: {HORIZONS_REPORT}")


@app.command("holdout")
def holdout_cmd(
    confirmo: Annotated[
        bool,
        typer.Option(
            "--confirmo-avaliacao-unica",
            help="Confirma a avaliação única do holdout, depois da aprovação do usuário.",
        ),
    ] = False,
    bootstrap_reps: Annotated[int, typer.Option(help="Reamostragens do bootstrap.")] = 200,
) -> None:
    """Fase 1: avaliação ÚNICA do holdout (jul–set/2026) com a configuração congelada (§7.1).

    Recusa rodar sem a confirmação e recusa uma segunda avaliação.
    """
    if HOLDOUT_EVIDENCE.exists():
        typer.echo(
            f"O holdout já foi avaliado ({HOLDOUT_EVIDENCE}); não existe segunda avaliação.",
            err=True,
        )
        raise typer.Exit(EXIT_SOURCE_ERROR)
    if not confirmo:
        typer.echo(
            "Avaliação única e sem volta: rode com --confirmo-avaliacao-unica, só depois da "
            "aprovação do usuário (docs/fase1_benchmark.md §7.1).",
            err=True,
        )
        raise typer.Exit(EXIT_SOURCE_ERROR)
    if not PANEL_PATH.exists() or not PANEL_COUNTS.exists():
        typer.echo("Painel ausente: rode `risco build-panel`.", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR)
    started = datetime.now(UTC).isoformat(timespec="seconds")
    panel = pd.read_parquet(PANEL_PATH)
    horizons = evaluate_horizons(
        panel,
        months=HOLDOUT_MONTHS,
        bootstrap_reps=bootstrap_reps,
        allow_holdout=True,
        with_ml=True,
    )
    daily = evaluate_baselines(
        _with_weather(panel),
        months=HOLDOUT_MONTHS,
        bootstrap_reps=bootstrap_reps,
        allow_holdout=True,
        ml=True,
    )
    payload: dict[str, Any] = {
        "avaliado_em": started,
        "configuracao": {"modelos_produto": PRODUCT_MODELS, "secao": "fase1_benchmark §7.1"},
        "gate": gate_f1(horizons),
        "horizontes": horizons,
        "diario": daily,
    }
    counts = json.loads(PANEL_COUNTS.read_text(encoding="utf-8"))
    HOLDOUT_HORIZONS_REPORT.write_text(
        render_horizons_report(horizons, holdout=True), encoding="utf-8", newline="\n"
    )
    HOLDOUT_DAILY_REPORT.write_text(
        render_benchmark_report(counts, daily, holdout=True), encoding="utf-8", newline="\n"
    )
    HOLDOUT_REPORT.write_text(render_holdout_report(payload), encoding="utf-8", newline="\n")
    # O JSON por último: a existência dele é a trava contra uma segunda avaliação.
    HOLDOUT_EVIDENCE.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, default=str) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    typer.echo(f"Recomendação do gate F1: {payload['gate']['recomendacao']}")
    typer.echo(f"Relatório: {HOLDOUT_REPORT}")


@app.command("enso-context")
def enso_context_cmd() -> None:
    """Contexto ENSO (D-010): El Niño × chuva × interrupções na quadra chuvosa (descritivo)."""
    for path in (RAIN_DAILY_PATH, TRECHOS_PATH, PANEL_PATH, CIRCUITS_GEO_PATH):
        if not path.exists():
            typer.echo(f"{path} ausente: rode as etapas anteriores.", err=True)
            raise typer.Exit(EXIT_SOURCE_ERROR)
    try:
        page = latest_roni_page(CPC_RONI_DIR)
        roni = parse_roni_table(page.read_text(encoding="utf-8", errors="replace"))
    except RiscoEnergiaError as exc:
        typer.echo(f"Erro no RONI: {exc}", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR) from exc
    trechos = [p for p in (TRECHOS_HISTORY_PATH, TRECHOS_PATH) if p.exists()]
    uc_total = float(pd.read_parquet(CIRCUITS_GEO_PATH, columns=["uc_total"])["uc_total"].sum())
    panel = pd.read_parquet(PANEL_PATH, columns=["dia", "mes_do_ano", "y_k100"])
    con = connect()
    result = build_enso_context(con, roni, RAIN_DAILY_PATH, trechos, uc_total, panel)
    if WIND_DAILY_PATH.exists():
        rain_monthly = add_anomaly(
            rain_by_period(con, RAIN_DAILY_PATH, "mes"),
            "chuva_mm",
            "anomalia_chuva",
            RAIN_NORMAL_YEARS,
            "mes",
        )
        result["mecanismos"] = build_mechanism_context(
            con,
            roni,
            rain_monthly,
            WIND_DAILY_PATH,
            trechos,
            uc_total,
            temp_path=TEMP_DAILY_PATH if TEMP_DAILY_PATH.exists() else None,
            load_path=ONS_LOAD_DAILY_PATH if ONS_LOAD_DAILY_PATH.exists() else None,
        )
    result["fonte_roni"] = {
        "arquivo": page.name,
        "sha256": hashlib.sha256(page.read_bytes()).hexdigest(),
    }
    ENSO_EVIDENCE.write_text(
        json.dumps(result, ensure_ascii=False, indent=2, default=str) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    ENSO_REPORT.write_text(render_enso_report(result), encoding="utf-8", newline="\n")
    longa, mensal = result["serie_longa"], result["mensal"]
    typer.echo(
        f"Chuva × El Niño ({longa['n_anos']} quadras): "
        f"Spearman {longa['spearman_roni_chuva']:.2f}; "
        f"chuva × horas mês a mês: {mensal['spearman_chuva_horas']:.2f} "
        f"(quadra: {mensal['spearman_chuva_horas_quadra']:.2f})"
    )
    typer.echo(f"Relatório: {ENSO_REPORT}")


@app.command("season-outlook")
def season_outlook_cmd() -> None:
    """Perspectiva da quadra chuvosa (D-031): cenários de horas sem energia por município.

    Gera `reports/f2_quadra_2027.json` e `.md`; o `build-site` usa o JSON, se existir. Mesmos
    municípios da ficha (município dominante dos 12 meses mais recentes, ≥ 50 consumidores).
    """
    needed = (RAIN_DAILY_PATH, TEMP_DAILY_PATH, TRECHOS_PATH, PANEL_PATH, CIRCUITS_GEO_PATH)
    for path in needed:
        if not path.exists():
            typer.echo(f"{path} ausente: rode as etapas anteriores.", err=True)
            raise typer.Exit(EXIT_SOURCE_ERROR)
    try:
        page = latest_roni_page(CPC_RONI_DIR)
        roni = parse_roni_table(page.read_text(encoding="utf-8", errors="replace"))
    except RiscoEnergiaError as exc:
        typer.echo(f"Erro no RONI: {exc}", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR) from exc
    con = connect()
    data_until = pd.to_datetime(pd.read_parquet(PANEL_PATH, columns=["dia"])["dia"]).max().date()
    circuits, _ = site_circuits(con, TRECHOS_PATH, CIRCUITS_GEO_PATH, data_until)
    mun = municipality_sheet(circuits)
    mun = mun[mun["municipio_ibge"].notna() & (mun["uc_total"] >= SITE_MIN_UC)]
    uc = pd.Series(mun["uc_total"].to_numpy(dtype=float), index=mun["municipio_ibge"].astype(str))
    mapping = circuits.loc[
        circuits["municipio_ibge"].notna() & (circuits["uc_total"] > 0),
        ["alimentador", "municipio_ibge"],
    ].astype({"municipio_ibge": str})
    mapping = mapping[mapping["municipio_ibge"].isin(uc.index)]
    years = list(range(OUTLOOK_REFERENCE_YEARS[0], OUTLOOK_REFERENCE_YEARS[1] + 1))
    trechos = [p for p in (TRECHOS_HISTORY_PATH, TRECHOS_PATH) if p.exists()]
    try:
        hours, coverage = municipal_quadra_hours(con, trechos, mapping, years)
        result = build_outlook(
            hours,
            coverage,
            uc,
            rain_monthly=rain_by_period(con, RAIN_DAILY_PATH, "mes"),
            rain_quadra=rain_by_period(con, RAIN_DAILY_PATH, "quadra"),
            temp_monthly=temperature_by_month(con, TEMP_DAILY_PATH),
            roni=roni,
            years=years,
            target_year=OUTLOOK_TARGET_YEAR,
        )
    except RiscoEnergiaError as exc:
        typer.echo(f"Erro na perspectiva da quadra: {exc}", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR) from exc
    result["fonte_roni"] = {
        "arquivo": page.name,
        "sha256": hashlib.sha256(page.read_bytes()).hexdigest(),
    }
    OUTLOOK_EVIDENCE.write_text(
        json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    OUTLOOK_REPORT.write_text(render_outlook_report(result), encoding="utf-8", newline="\n")
    v, est = result["validacao"], result["estado"]
    s = v["somas"]
    typer.echo(
        f"Validação: ajuste pelo clima {'aprovado' if v['usar_clima'] else 'reprovado'} "
        f"(estado {s['erro_estado_clima']:.2f} contra {s['erro_estado_base']:.2f} h; "
        f"municípios {s['erro_municipios_clima']:.2f} contra {s['erro_municipios_base']:.2f} h)"
    )
    typer.echo(
        f"Estado: média {est['historico']['media']:.1f} h; El Niño típico "
        f"{est['cenarios']['tipico']['central']:.1f} h (faixa {est['faixa_el_nino'][0]:.1f}–"
        f"{est['faixa_el_nino'][1]:.1f} h)"
    )
    typer.echo(f"Relatório: {OUTLOOK_REPORT}")


def _site_inputs(product: bool) -> SiteInputs:
    """Entradas do site do CE: as do produto (rotina diária, D-036) ou as da pesquisa."""
    return ce_site_inputs(product)


def _publish_site(content: SiteContent) -> SiteSummary:
    """Gera o site v1 numa pasta temporária e só então troca o que está em `data/site/`."""
    tmp = SITE_DIR.with_name(SITE_DIR.name + ".novo")
    if tmp.exists():
        shutil.rmtree(tmp)
    summary = write_site(content, tmp)
    replace_dir(tmp, SITE_DIR)
    return replace(summary, index=SITE_DIR / summary.index.name)


def _publish_api_file(content: SiteContent, product: bool) -> str | None:
    """Grava `ce.json` (D-038, esquema 3 da D-056). Devolve a mensagem de erro, ou None."""
    try:
        path = publish_ce(
            connect(), content, _site_inputs(product), ce_snapshot(product), datetime.now(UTC)
        )
    except RiscoEnergiaError as exc:
        logger.error("publication.failed state=ce error=%s", exc)
        return str(exc)
    logger.info("publication.written path=%s", path)
    return None


def _echo_site(summary: SiteSummary, origin: str) -> None:
    typer.echo(
        f"{summary.municipalities} municípios, {summary.circuits} circuitos; chance média no "
        f"estado: semana {summary.chance_week:.0%}, mês {summary.chance_month:.0%}"
    )
    typer.echo(
        f"Dados ({origin}) até {summary.data_until}; ficha: {summary.sheet_label}; "
        f"meses: {summary.profile_label}"
    )
    typer.echo(f"Vitrine: {summary.products} produtos" if summary.products else "Vitrine: nenhuma")
    for warning in summary.warnings:
        typer.echo(f"Aviso: {warning}")
    typer.echo(f"Protótipo: {summary.index}")


@app.command("build-site")
def build_site_cmd(
    hoje: Annotated[
        str | None, typer.Option(help="Data de referência AAAA-MM-DD (padrão: hoje).")
    ] = None,
) -> None:
    """Produto: protótipo estático da ficha em data/site/ (fora do Git; publicar é decisão sua).

    As chances valem para a próxima semana e o próximo mês a partir de hoje. Usa os dados do
    produto quando a rotina diária já rodou (D-036); senão, os da pesquisa. Grava também o
    arquivo de publicação da API em data/produto/publicacao/ (D-038).
    """
    today = date.fromisoformat(hoje) if hoje else date.today()
    product = PRODUCT_PANEL.exists() and PRODUCT_TRECHOS.exists()
    try:
        content = assemble_site(connect(), _site_inputs(product), today)
        summary = _publish_site(content)
    except RiscoEnergiaError as exc:
        typer.echo(f"Erro ao gerar o site: {exc}", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR) from exc
    _echo_site(summary, "produto" if product else "pesquisa")
    error = _publish_api_file(content, product)
    if error:
        typer.echo(f"Erro ao gravar a publicação da API: {error}", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR)
    typer.echo(f"Publicação da API: {PUBLICATION_DIR}")


def _attach_run_log(today: date) -> Path:
    """Log da rotina em arquivo, além do terminal: o Agendador do Windows não guarda a saída."""
    PRODUCT_LOG_DIR.mkdir(parents=True, exist_ok=True)
    path = PRODUCT_LOG_DIR / f"update_{today.isoformat()}.log"
    handler = logging.FileHandler(path, encoding="utf-8")
    handler.setFormatter(
        logging.Formatter("%(asctime)s level=%(levelname)s logger=%(name)s %(message)s")
    )
    logging.getLogger().addHandler(handler)
    return path


def _check_room(needed: int) -> None:
    """Mesmo orçamento do `download` (5 GB para dados brutos) e folga mínima de disco."""
    used = directory_size(RAW_DIR) + directory_size(PRODUCT_RAW_DIR)
    if used + needed > DISK_BUDGET_BYTES:
        raise DiskBudgetError(
            f"A versão nova levaria os dados brutos a {used + needed} bytes, acima do orçamento "
            f"de {DISK_BUDGET_BYTES}. Peça aprovação ao usuário antes de aumentar o orçamento."
        )
    free = shutil.disk_usage(PROJECT_ROOT).free
    if needed + FREE_SPACE_MARGIN_BYTES > free:
        raise DiskBudgetError(
            f"Espaço livre insuficiente: a versão nova tem {needed} bytes e há {free} livres "
            f"(folga exigida: {FREE_SPACE_MARGIN_BYTES})."
        )


def _ingest_year(client: httpx.Client, version: SourceVersion) -> YearState:
    """Baixa a versão nova de um ano (nome próprio, sem emendar outra versão) e extrai a Enel CE."""
    name = version_filename(version)
    raw = PRODUCT_RAW_DIR / name
    if not raw.exists():
        _check_room(version.size_bytes or 0)
    download_file(client, version.url, raw, version.size_bytes)
    try:
        ensure_usable_snapshot(connect(), raw, version.year)
    except SnapshotRejectedError:
        # Um arquivo de 2 KB não ocupa espaço, mas também não pode ser lido como versão boa.
        raw.unlink(missing_ok=True)
        raise
    sha = sha256_file(raw)
    extract = PRODUCT_DIR / "extratos" / name
    counts = extract_distributor(connect(), raw, extract, DISTRIBUTOR_CNPJ)
    logger.info(
        "update.ingested year=%d bytes=%s sha256=%s counts=%s",
        version.year,
        version.size_bytes,
        sha,
        asdict(counts),
    )
    return YearState(
        year=version.year,
        url=version.url,
        size_bytes=version.size_bytes,
        last_modified=version.last_modified,
        sha256=sha,
        raw_path=relative(raw, PROJECT_ROOT),
        extract_path=relative(extract, PROJECT_ROOT),
    )


def _rebuild_product(state: dict[int, YearState], today: date) -> date:
    """Trechos e painel do produto, montados ao lado e trocados só no fim. Devolve o último
    dia publicado."""
    con = connect()
    work = PRODUCT_DIR / "novo"
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    sources = [(SCHEMAS[y], PROJECT_ROOT / state[y].extract_path) for y in sorted(state)]
    trechos = work / PRODUCT_TRECHOS.name
    build_trechos(con, sources, trechos)
    row = con.execute(f"SELECT max(inicio)::DATE FROM {parquet_relation(trechos)}").fetchone()
    max_day = row[0] if row else None
    if not isinstance(max_day, date):
        raise DataSchemaError(f"Trechos do produto sem data de início válida: {max_day!r}")
    # Uma data além de ontem só pode ser erro de registro; o painel não passa de ontem.
    last_day = min(max_day, today - timedelta(days=1))
    panel = work / PRODUCT_PANEL.name
    start = date.fromisoformat(PANEL_WINDOW[0])
    counts = build_panel(
        con,
        [TRECHOS_HISTORY_PATH, trechos],
        CIRCUITS_PATH,
        CIRCUITS_GEO_PATH,
        panel,
        start,
        panel_end(last_day),
    )
    trechos.replace(PRODUCT_TRECHOS)
    panel.replace(PRODUCT_PANEL)
    shutil.rmtree(work)
    logger.info("update.rebuilt last_day=%s panel_rows=%s", last_day, counts.get("linhas"))
    return last_day


def _run_update(today: date, record: dict[str, Any]) -> int:
    """Uma execução da rotina. Devolve o código de saída (ver `update`)."""
    code = 0
    state = load_state(PRODUCT_STATE)
    if not state:
        state = bootstrap_state(
            load_manifest(SOURCES_MANIFEST),
            load_records(DOWNLOADS_RECORD),
            PRODUCT_YEARS,
            _interim_path,
            PROJECT_ROOT,
        )
        save_state(state, PRODUCT_STATE)
        record["avisos"].append("estado inicial copiado dos downloads da pesquisa")
    rebuild = not (PRODUCT_TRECHOS.exists() and PRODUCT_PANEL.exists())
    new_state = dict(state)
    try:
        with make_client() as client:
            package = ckan.package_show(client, CKAN_INTERRUPTIONS_DATASET)
            versions = catalog_versions(package.resources)
            plan = plan_update(state, versions, PRODUCT_YEARS)
            record["catalogo"] = "ok"
            record["avisos"] += [
                f"{y} apareceu no catálogo: confira o esquema antes de incluir o ano na rotina"
                for y in plan.new_years
            ]
            record["avisos"] += [
                f"{y} sumiu do catálogo; a rotina segue com a versão já baixada"
                for y in plan.missing
            ]
            for year in plan.changed:
                new_state[year] = _ingest_year(client, versions[year])
                record["anos_atualizados"].append(year)
                rebuild = True
    except RiscoEnergiaError as exc:
        logger.error("update.catalog_failed error=%s", exc)
        record["catalogo"] = f"erro: {exc}"
        code = EXIT_SOURCE_ERROR
    if rebuild:
        try:
            record["dados_ate"] = _rebuild_product(new_state, today).isoformat()
            save_state(new_state, PRODUCT_STATE)
            for old in superseded_files(new_state, PRODUCT_RAW_DIR, PROJECT_ROOT):
                old.unlink()
                (PRODUCT_DIR / "extratos" / old.name).unlink(missing_ok=True)
                logger.info("update.removed_old_version path=%s", old)
        except RiscoEnergiaError as exc:
            # O estado e os dados do produto continuam os anteriores, que estão íntegros.
            logger.error("update.rebuild_failed error=%s", exc)
            record["reconstrucao"] = f"erro: {exc}"
            code = EXIT_SOURCE_ERROR
    try:
        content = assemble_site(connect(), _site_inputs(product=True), today)
        summary = _publish_site(content)
    except RiscoEnergiaError as exc:
        logger.error("update.site_failed error=%s", exc)
        record["site"] = f"erro: {exc}"
        return EXIT_SITE_ERROR
    record["site"] = "ok"
    error = _publish_api_file(content, product=True)
    record["publicacao"] = f"erro: {error}" if error else "ok"
    if error:
        code = code or EXIT_SOURCE_ERROR
    record["produtos"] = summary.products
    record["avisos"] += list(summary.warnings)
    record["dados_ate"] = summary.data_until.isoformat()
    record["chances"] = {
        "semana": round(summary.chance_week, 3),
        "mes": round(summary.chance_month, 3),
    }
    # SP depois do CE e independente dele (D-054 §5.7): uma falha de SP vira status e o
    # `sp.json` anterior fica no lugar.
    sp = update_sp(product_connection(), new_state, today, changed=bool(record["anos_atualizados"]))
    record["sp"] = sp
    if sp["status"] != "ok":
        code = code or EXIT_SOURCE_ERROR
    return code


@app.command("update")
def update_cmd(
    hoje: Annotated[
        str | None, typer.Option(help="Data de referência AAAA-MM-DD (padrão: hoje).")
    ] = None,
    status: Annotated[bool, typer.Option(help="Só mostra a última execução.")] = False,
) -> None:
    """Rotina diária do produto (D-036): confere o catálogo da ANEEL, incorpora versões novas
    dos anos conhecidos e gera o site com a data de hoje.

    Saída 0: tudo certo. Saída 2: catálogo, download ou reconstrução falhou, e o site foi
    gerado com os dados anteriores; ou o arquivo de publicação da API (D-038) não foi
    gravado, e o anterior continua. Saída 3: o site não foi gerado, e o anterior continua.
    Um ano novo no catálogo vira aviso: entra só depois de o esquema ser conferido.
    SP é montado depois do CE e é independente dele: se SP falhar, o `sp.json` anterior fica
    e a saída é 2.
    """
    if status:
        run = last_run(PRODUCT_RUNS)
        typer.echo(
            json.dumps(run, ensure_ascii=False, indent=2) if run else "Nenhuma execução registrada."
        )
        return
    # Pelo Agendador do Windows a saída não é UTF-8; um caractere sem equivalente não pode
    # derrubar a rotina depois do trabalho feito.
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(errors="replace")
    today = date.fromisoformat(hoje) if hoje else date.today()
    log_path = _attach_run_log(today)
    record: dict[str, Any] = {
        "inicio": datetime.now(UTC).isoformat(timespec="seconds"),
        "hoje": today.isoformat(),
        "anos_atualizados": [],
        "avisos": [],
    }
    try:
        with UpdateLock(PRODUCT_LOCK, timedelta(hours=PRODUCT_LOCK_STALE_HOURS)):
            code = _run_update(today, record)
    except UpdateInProgressError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc
    except RiscoEnergiaError as exc:
        logger.error("update.failed error=%s", exc)
        record["erro"] = str(exc)
        code = EXIT_SITE_ERROR
    except (Exception, KeyboardInterrupt) as exc:
        # Falha fora do previsto: grava o traceback no log e a execução no histórico antes
        # de relançar. Rodando pelo Agendador, sem console, ela sumiria sem deixar rastro.
        logger.exception("update.unexpected error=%r", exc)
        record["erro"] = f"inesperado: {exc!r}"
        record["fim"] = datetime.now(UTC).isoformat(timespec="seconds")
        record["codigo_saida"] = EXIT_SITE_ERROR
        append_run(record, PRODUCT_RUNS)
        raise
    record["fim"] = datetime.now(UTC).isoformat(timespec="seconds")
    record["codigo_saida"] = code
    append_run(record, PRODUCT_RUNS)
    typer.echo(json.dumps(record, ensure_ascii=False, indent=2))
    typer.echo(f"Log: {log_path}")
    if code:
        raise typer.Exit(code)


@app.command("reliability-sheet")
def reliability_sheet_cmd() -> None:
    """Produto: ficha de confiabilidade por circuito e município (D-013)."""
    for path in (TRECHOS_PATH, CIRCUITS_GEO_PATH):
        if not path.exists():
            typer.echo(f"{path} ausente: rode as etapas da Fase 0.", err=True)
            raise typer.Exit(EXIT_SOURCE_ERROR)
    start, end = (date.fromisoformat(d) for d in RELIABILITY_PERIOD)
    m_start, m_end = (date.fromisoformat(d) for d in RELIABILITY_MUNICIPALITY_PERIOD)
    con = connect()
    circuits = circuit_sheet(con, TRECHOS_PATH, CIRCUITS_GEO_PATH, start, end, m_start, m_end)
    municipalities = municipality_sheet(circuits)
    RELIABILITY_CIRCUITS_PATH.parent.mkdir(parents=True, exist_ok=True)
    circuits.to_parquet(RELIABILITY_CIRCUITS_PATH, index=False)
    municipalities.to_parquet(RELIABILITY_MUNICIPALITIES_PATH, index=False)
    payload: dict[str, Any] = {
        "periodo": list(RELIABILITY_PERIOD),
        "periodo_municipio": list(RELIABILITY_MUNICIPALITY_PERIOD),
        "resumo": summarize(circuits, municipalities),
        "perfil_estado": state_profile(con, TRECHOS_PATH, start, end),
    }
    RELIABILITY_EVIDENCE.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, default=str) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    RELIABILITY_REPORT.write_text(render_product_report(payload), encoding="utf-8", newline="\n")
    q = payload["resumo"]["horas_por_uc_circuitos"]
    typer.echo(
        f"Horas por consumidor (circuitos): p10 {q['p10']:.1f}, p50 {q['p50']:.1f}, "
        f"p90 {q['p90']:.1f}"
    )
    typer.echo(f"Relatório: {RELIABILITY_REPORT}")


@app.command("profile-interruptions")
def profile_interruptions_cmd() -> None:
    """F0.2: diff de esquema, unidade de observação e inspeção da BDGD."""
    try:
        records = load_records(DOWNLOADS_RECORD)
        if not EXTRACT_COUNTS.exists():
            raise DataSchemaError(
                "Contagens da extração ausentes: rode `risco extract-interruptions`."
            )
        saved = json.loads(EXTRACT_COUNTS.read_text(encoding="utf-8"))["years"]
        years = []
        for year in STUDY_YEARS:
            record = find_record(records, "aneel_interrupcoes", f"{year}.parquet")
            years.append(
                YearInputs(
                    year=year,
                    raw=record,
                    raw_path=PROJECT_ROOT / record.path,
                    interim_path=_interim_path(year),
                    extract_counts=ExtractCounts(**saved[str(year)]),
                )
            )
        bdgd_record = find_record(records, "aneel_bdgd_enel_ce", BDGD_SELECTED_DATES[0])
        audit = run_schema_audit(connect(), years, bdgd_record, PROJECT_ROOT / bdgd_record.path)
    except RiscoEnergiaError as exc:
        logger.error("profile.failed error=%s", exc)
        typer.echo(f"Erro no perfil: {exc}", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR) from exc
    SCHEMA_REPORT.parent.mkdir(parents=True, exist_ok=True)
    SCHEMA_REPORT.write_text(render_schema_report(audit), encoding="utf-8", newline="\n")
    COLUMN_INVENTORY.write_text(inventory_json(audit) + "\n", encoding="utf-8", newline="\n")
    typer.echo(f"Relatório: {SCHEMA_REPORT}")
    typer.echo(f"Inventário: {COLUMN_INVENTORY}")
