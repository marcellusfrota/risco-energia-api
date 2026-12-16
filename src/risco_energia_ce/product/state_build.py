"""Montar, conferir e gravar a publicação de cada estado (D-054 §5.6 e §5.7).

Usado pela rotina (`risco update`) e por `risco product publish`. O CE vem da montagem de
hoje (`assemble_site`) mais os campos do esquema 2; SP, da montagem própria (`region_site`).
"""

from collections.abc import Mapping, Set
from datetime import datetime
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
    PRODUCT_TRECHOS,
    PUBLICATION_DIR,
    TRECHOS_HISTORY_PATH,
    TRECHOS_PATH,
    VITRINE_FILE,
)
from risco_energia_ce.errors import MissingInputError
from risco_energia_ce.geo.municipality_localizable import localizable_by_municipality
from risco_energia_ce.product.ce_state import ce_state_data
from risco_energia_ce.product.publication import write_publication
from risco_energia_ce.product.publication_checks import check_state_data
from risco_energia_ce.product.site_build import SiteContent, SiteInputs
from risco_energia_ce.product.without_sheet import ibge_names
from risco_energia_ce.regions import CE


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
