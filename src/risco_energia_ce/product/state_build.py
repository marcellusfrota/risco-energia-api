"""Montar, conferir e gravar a publicação de cada estado (D-054 §5.6 e §5.7).

Usado pela rotina (`risco update`) e por `risco product publish`. O CE vem da montagem de
hoje (`assemble_site`) mais os campos do esquema 2; SP, da montagem própria (`region_site`).
Nos dois, o esquema 3 acrescenta a página de cada distribuidora (D-056).
"""

import json
import logging
from collections.abc import Mapping, Set
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd

from risco_energia_ce.config import (
    CIRCUITS_GEO_PATH,
    DISTRIBUTOR_SERIES_FIRST_YEAR,
    HOLDOUT_EVIDENCE,
    IBGE_MUNICIPALITIES,
    JOIN_AUDIT_PATH,
    OUTLOOK_EVIDENCE,
    PANEL_PATH,
    PRODUCT_FITS_DIR,
    PRODUCT_PANEL,
    PRODUCT_SP_DIR,
    PRODUCT_STATE,
    PRODUCT_TRECHOS,
    PRODUCT_YEARS,
    PROJECT_ROOT,
    PUBLICATION_DIR,
    SITE_MIN_UC,
    SOURCES_MANIFEST,
    SP_SHEET_FIRST_MONTH,
    TRECHOS_HISTORY_PATH,
    TRECHOS_PATH,
    VITRINE_FILE,
)
from risco_energia_ce.errors import MissingInputError, RiscoEnergiaError
from risco_energia_ce.geo.municipality_localizable import localizable_by_municipality
from risco_energia_ce.matching.feeder_join import SP_RULES
from risco_energia_ce.modeling.region_protocol import FROZEN
from risco_energia_ce.product.ce_state import ce_state_data
from risco_energia_ce.product.distributor_inputs import materialize_aggregates
from risco_energia_ce.product.distributor_model import model_block, state_validations
from risco_energia_ce.product.distributor_page import PageInputs, distributor_page, with_pages
from risco_energia_ce.product.distributor_quality import (
    missing_since,
    network_counts,
    quality_record,
)
from risco_energia_ce.product.forecast_record import forecast_record, write_forecast_record
from risco_energia_ce.product.publication import write_publication
from risco_energia_ce.product.publication_checks import check_state_data
from risco_energia_ce.product.region_product import (
    ProductVersion,
    RegionProductPaths,
    rebuild_region_product,
)
from risco_energia_ce.product.region_site import RegionSiteInputs, assemble_region_site
from risco_energia_ce.product.site_build import SiteContent, SiteInputs
from risco_energia_ce.product.update import YearState, load_state, snapshot_from_state
from risco_energia_ce.product.without_sheet import ibge_names
from risco_energia_ce.region_paths import RegionPaths
from risco_energia_ce.regions import CE, SP
from risco_energia_ce.sources.manifest import load_manifest

logger = logging.getLogger(__name__)


def ce_site_inputs(product: bool) -> SiteInputs:
    """Entradas do site do CE: as do produto (rotina diária, D-036) ou as da pesquisa."""
    panel, trechos = (PRODUCT_PANEL, PRODUCT_TRECHOS) if product else (PANEL_PATH, TRECHOS_PATH)
    return SiteInputs(
        panel=panel,
        trechos=trechos,
        trechos_history=TRECHOS_HISTORY_PATH,
        circuits_geo=CIRCUITS_GEO_PATH,
        municipalities=IBGE_MUNICIPALITIES,
        holdout=HOLDOUT_EVIDENCE,
        outlook=OUTLOOK_EVIDENCE,
        vitrine=VITRINE_FILE,
        fits=PRODUCT_FITS_DIR / "ce" if product else None,
    )


def ce_snapshot(product: bool) -> date | None:
    """Retrato do arquivo da ANEEL do ano mais recente que montou os dados do CE.

    No produto, o do estado da rotina, que é a versão que os trechos do produto leram; na
    pesquisa, o do manifesto das fontes. Sem registro, `None`.
    """
    if product:
        state = load_state(PRODUCT_STATE)
        if not state:
            return None
        last_modified = state[max(state)].last_modified
        return date.fromisoformat(last_modified[:10]) if last_modified else None
    for _, last_modified in manifest_snapshots(max(PRODUCT_YEARS)):
        if last_modified:
            return date.fromisoformat(last_modified[:10])
    return None


def ce_pages(
    con: duckdb.DuckDBPyConnection,
    data: Mapping[str, Any],
    content: SiteContent,
    inputs: SiteInputs,
    snapshot: date | None,
) -> dict[str, dict[str, Any]]:
    """Página da Enel CE: todos os trechos desde 2018 (histórico + recentes), sem arquivo
    intermediário (os agregados ficam em tabelas temporárias da conexão)."""
    if not inputs.holdout.exists():
        raise MissingInputError(f"Holdout do CE ausente ({inputs.holdout}): rode `risco holdout`.")
    slug = CE.distributors[0].slug
    # Ao contrário do site v1, a página precisa dos dois arquivos: sem o histórico, a série
    # desde 2018 sairia com anos vazios sem aviso.
    trechos = [inputs.trechos_history, inputs.trechos]
    absent = [p.name for p in trechos if not p.exists()]
    if absent:
        raise MissingInputError(f"Trechos do CE ausentes para a página da distribuidora: {absent}.")
    hours, durations = materialize_aggregates(con, trechos, "ce")
    # Regra do CE para os mantidos: o alimentador tem rede na BDGD (`circuitos_geo`).
    counts = network_counts(con, trechos, inputs.circuits_geo)
    quality = quality_record(
        con, trechos, counts, CE.ibge_prefix, snapshot, DISTRIBUTOR_SERIES_FIRST_YEAR
    )
    data_until = date.fromisoformat(str(data["previsao"]["dados_ate"]))
    missing = missing_since(
        con, trechos, date(DISTRIBUTOR_SERIES_FIRST_YEAR, 1, 1), date(data_until.year + 1, 1, 1)
    )
    holdout = json.loads(inputs.holdout.read_text(encoding="utf-8"))
    page_inputs = PageInputs(
        slug=slug,
        hours=hours,
        durations=durations,
        network=pd.read_parquet(inputs.circuits_geo, columns=["CTMT", "uc_total"]),
        quality=quality,
        missing=tuple(missing),
        model=model_block(holdout, state_validations(holdout)),
    )
    circuits = content.circuits.assign(distribuidora=slug)
    return {slug: distributor_page(con, page_inputs, data, circuits, SITE_MIN_UC)}


def ce_publication_data(
    con: duckdb.DuckDBPyConnection,
    content: SiteContent,
    inputs: SiteInputs,
    snapshot: date | None,
) -> dict[str, Any]:
    """Dados do CE no esquema 3; o motivo das cidades sem ficha vem da junção da pesquisa."""
    if not JOIN_AUDIT_PATH.exists():
        raise MissingInputError(
            f"Junção do CE ausente ({JOIN_AUDIT_PATH}): rode `risco audit network`."
        )
    localizable = localizable_by_municipality(
        con, {CE.distributors[0].slug: JOIN_AUDIT_PATH}, CE.ibge_prefix
    )
    data = ce_state_data(content.data, ibge_names(IBGE_MUNICIPALITIES), localizable)
    return with_pages(data, ce_pages(con, data, content, inputs, snapshot))


def publish_state(
    data: Mapping[str, Any],
    ibge_codes: Set[str],
    out_dir: Path,
    generated_at: datetime,
    forecasts: Mapping[str, pd.DataFrame],
) -> Path:
    """Confere e grava a publicação e, com a mesma hora, o registro das chances por circuito.

    Se a conferência falhar, os arquivos anteriores ficam."""
    check_state_data(data, ibge_codes)
    record = forecast_record(data, forecasts, generated_at)
    path = write_publication(data, out_dir, generated_at)
    write_forecast_record(record, out_dir)
    return path


def publish_ce(
    con: duckdb.DuckDBPyConnection,
    content: SiteContent,
    inputs: SiteInputs,
    snapshot: date | None,
    generated_at: datetime,
    out_dir: Path = PUBLICATION_DIR,
) -> Path:
    """Publicação do CE (`ce.json`) a partir do que o site v1 já montou e das entradas dele."""
    data = ce_publication_data(con, content, inputs, snapshot)
    codes = set(ibge_names(IBGE_MUNICIPALITIES))
    return publish_state(data, codes, out_dir, generated_at, content.forecasts)


def sp_paths() -> RegionProductPaths:
    """Pastas do produto de SP (`data/produto/sp/`)."""
    return RegionProductPaths(PRODUCT_SP_DIR)


def raw_by_year(state: Mapping[int, YearState]) -> dict[int, Path]:
    """Arquivos nacionais da ANEEL que a rotina baixou para o CE (um por ano da rotina)."""
    return {y: PROJECT_ROOT / s.raw_path for y, s in sorted(state.items()) if y in PRODUCT_YEARS}


def sp_product_ready(paths: RegionProductPaths) -> bool:
    """Os painéis, as entradas da ficha e da página da distribuidora e `versao.json` de SP
    estão em `atual/`."""
    current = paths.current
    files = [paths.panel(current, d.slug) for d in SP.distributors]
    files += [paths.sheet_trechos(current), paths.sheet_circuits(current), paths.info(current)]
    for d in SP.distributors:
        files += [
            paths.distributor_hours(current, d.slug),
            paths.distributor_durations(current, d.slug),
            paths.distributor_quality(current, d.slug),
        ]
    return all(p.exists() for p in files)


def manifest_snapshots(year: int) -> list[tuple[int | None, str | None]]:
    """(tamanho, last_modified) dos arquivos de interrupções do ano no manifesto das fontes."""
    return [
        (r.size_bytes_catalog, r.last_modified)
        for source in load_manifest(SOURCES_MANIFEST).sources
        if source.source_id == "aneel_interrupcoes"
        for r in source.resources
        if r.name.endswith(f"{year}.parquet")
    ]


def _sp_extracted(raw: Path) -> bool:
    """Todas as distribuidoras de SP já têm extrato de `raw`: a remontagem não abre o arquivo."""
    return all(sp_paths().extract(d.slug, raw).exists() for d in SP.distributors)


def rebuild_sp(
    con: duckdb.DuckDBPyConnection, state: Mapping[int, YearState], today: date
) -> ProductVersion:
    """Remonta os dados do produto de SP com os arquivos da ANEEL da rotina.

    Um arquivo nacional só precisa estar em disco se faltar algum extrato dele.
    """
    raw = raw_by_year(state)
    if not raw:
        raise MissingInputError("Estado do produto sem arquivos da ANEEL: rode `risco update`.")
    absent = [str(p) for p in raw.values() if not p.exists() and not _sp_extracted(p)]
    if absent:
        raise MissingInputError(f"Arquivos da ANEEL do estado do produto ausentes: {absent}")
    # O retrato do arquivo mais recente: o do estado da rotina se o tamanho bater; senão, o
    # do manifesto das fontes (o estado pode ter ficado para trás do arquivo em disco).
    last = max(raw)
    snapshot = snapshot_from_state(raw[last], state[last], manifest_snapshots(last))
    if snapshot is None:
        logger.warning("rebuild_sp.unknown_snapshot year=%d raw=%s", last, raw[last].name)
    return rebuild_region_product(
        con, SP, RegionPaths(SP), raw, sp_paths(), SP_RULES, today, snapshot=snapshot
    )


def sp_site_inputs() -> RegionSiteInputs:
    """Entradas da publicação de SP: produto, pesquisa, holdout travado e meses sem dado."""
    research = RegionPaths(SP)
    return RegionSiteInputs(
        region=SP,
        product=sp_paths(),
        research=research,
        holdout=research.report("f1_holdout"),
        frozen_missing=FROZEN["sp"].missing_months,
        sheet_floor=SP_SHEET_FIRST_MONTH,
        fits=PRODUCT_FITS_DIR / "sp",
    )


def publish_sp(
    con: duckdb.DuckDBPyConnection,
    today: date,
    generated_at: datetime,
    out_dir: Path = PUBLICATION_DIR,
) -> Path:
    """Monta, confere e grava `sp.json`."""
    content = assemble_region_site(con, sp_site_inputs(), today)
    codes = set(ibge_names(RegionPaths(SP).municipalities))
    return publish_state(content.data, codes, out_dir, generated_at, content.forecasts)


def update_sp(
    con: duckdb.DuckDBPyConnection,
    state: Mapping[int, YearState],
    today: date,
    changed: bool,
) -> dict[str, Any]:
    """SP numa execução da rotina. Uma falha vira status: o CE já foi publicado e o `sp.json`
    anterior fica no lugar (D-054 §5.7)."""
    try:
        if changed or not sp_product_ready(sp_paths()):
            rebuild_sp(con, state, today)
        path = publish_sp(con, today, datetime.now(UTC))
    except RiscoEnergiaError as exc:
        logger.error("update.sp_failed error=%s", exc)
        return {"status": f"erro: {exc}"}
    return {"status": "ok", "arquivo": path.name}
