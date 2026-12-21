"""Montar, conferir e gravar a publicação de cada estado (D-054 §5.6 e §5.7).

Usado pela rotina (`risco update`) e por `risco product publish`. O CE vem da montagem de
hoje (`assemble_site`) mais os campos do esquema 2; SP, da montagem própria (`region_site`).
"""

import logging
from collections.abc import Mapping, Set
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import duckdb

from risco_energia_ce.config import (
    CIRCUITS_GEO_PATH,
    HOLDOUT_EVIDENCE,
    IBGE_MUNICIPALITIES,
    JOIN_AUDIT_PATH,
    OUTLOOK_EVIDENCE,
    PANEL_PATH,
    PRODUCT_PANEL,
    PRODUCT_SP_DIR,
    PRODUCT_TRECHOS,
    PRODUCT_YEARS,
    PROJECT_ROOT,
    PUBLICATION_DIR,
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
from risco_energia_ce.product.publication import write_publication
from risco_energia_ce.product.publication_checks import check_state_data
from risco_energia_ce.product.region_product import (
    ProductVersion,
    RegionProductPaths,
    rebuild_region_product,
)
from risco_energia_ce.product.region_site import RegionSiteInputs, assemble_region_site
from risco_energia_ce.product.site_build import SiteContent, SiteInputs
from risco_energia_ce.product.update import YearState, snapshot_of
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
    )


def ce_publication_data(con: duckdb.DuckDBPyConnection, data: Mapping[str, Any]) -> dict[str, Any]:
    """Dados do CE no esquema 2; o motivo das cidades sem ficha vem da junção da pesquisa."""
    if not JOIN_AUDIT_PATH.exists():
        raise MissingInputError(
            f"Junção do CE ausente ({JOIN_AUDIT_PATH}): rode `risco audit network`."
        )
    localizable = localizable_by_municipality(
        con, {CE.distributors[0].slug: JOIN_AUDIT_PATH}, CE.ibge_prefix
    )
    return ce_state_data(data, ibge_names(IBGE_MUNICIPALITIES), localizable)


def publish_state(
    data: Mapping[str, Any], ibge_codes: Set[str], out_dir: Path, generated_at: datetime
) -> Path:
    """Confere e grava; se a conferência falhar, o arquivo anterior fica."""
    check_state_data(data, ibge_codes)
    return write_publication(data, out_dir, generated_at)


def publish_ce(
    con: duckdb.DuckDBPyConnection,
    content: SiteContent,
    generated_at: datetime,
    out_dir: Path = PUBLICATION_DIR,
) -> Path:
    """Publicação do CE (`ce.json`) a partir do que o site v1 já montou."""
    data = ce_publication_data(con, content.data)
    return publish_state(data, set(ibge_names(IBGE_MUNICIPALITIES)), out_dir, generated_at)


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


def rebuild_sp(
    con: duckdb.DuckDBPyConnection, state: Mapping[int, YearState], today: date
) -> ProductVersion:
    """Remonta os dados do produto de SP com os arquivos da ANEEL da rotina."""
    raw = raw_by_year(state)
    if not raw:
        raise MissingInputError("Estado do produto sem arquivos da ANEEL: rode `risco update`.")
    absent = [str(p) for p in raw.values() if not p.exists()]
    if absent:
        raise MissingInputError(f"Arquivos da ANEEL do estado do produto ausentes: {absent}")
    # O retrato do arquivo mais recente: o do estado da rotina se o tamanho bater; senão, o
    # do manifesto das fontes (o estado pode ter ficado para trás do arquivo em disco).
    last = max(raw)
    snapshot = snapshot_of(
        raw[last],
        [(state[last].size_bytes, state[last].last_modified), *manifest_snapshots(last)],
    )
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
    )


def publish_sp(
    con: duckdb.DuckDBPyConnection,
    today: date,
    generated_at: datetime,
    out_dir: Path = PUBLICATION_DIR,
) -> Path:
    """Monta, confere e grava `sp.json`."""
    data = assemble_region_site(con, sp_site_inputs(), today)
    codes = set(ibge_names(RegionPaths(SP).municipalities))
    return publish_state(data, codes, out_dir, generated_at)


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
