"""Página da distribuidora (D-056): junta os blocos A a D no contrato do esquema 3.

A página usa o período e as cidades da publicação do estado (`ficha`, `municipios`,
`sem_ficha`) e os agregados da distribuidora. Ela não repete o conteúdo das páginas de
estado e de cidade: mostra o que só a distribuidora inteira tem.
"""

import copy
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any

import duckdb
import pandas as pd

from risco_energia_ce.config import DISTRIBUTOR_SERIES_FIRST_YEAR
from risco_energia_ce.product.distributor_character import character_block
from risco_energia_ce.product.distributor_cities import cities_block, header_block
from risco_energia_ce.product.distributor_inputs import window_from_ficha
from risco_energia_ce.product.distributor_series import series_block, series_windows

PAGE_KEYS = ("cabecalho", "serie", "carater", "cidades", "dados", "modelo")


@dataclass(frozen=True)
class PageInputs:
    """O que a página de uma distribuidora lê além da publicação do estado.

    `hours` e `durations` são os agregados (nome de tabela ou `read_parquet(...)`);
    `network` tem uma linha por circuito com rede (`CTMT`, `uc_total`); `quality` é o
    registro de `quality_record`; `missing`, os meses sem dado desde 2018; `model`, o bloco
    de `model_block`.
    """

    slug: str
    hours: str
    durations: str
    network: pd.DataFrame
    quality: Mapping[str, Any]
    missing: tuple[date, ...]
    model: Mapping[str, Any]


def character_period(ficha: Mapping[str, Any]) -> str:
    """Rótulo do período do caráter, com os meses que a janela da ficha deixa de fora.

    A conta do caráter usa `window_from_ficha`, que tira os `meses_fora` da ficha do estado
    (em SP, setembro de 2026). O rótulo diz isso como a página do estado: "…, sem setembro de 2026".
    """
    excluded = ficha.get("meses_fora_rotulo")
    return f"{ficha['rotulo']}, sem {excluded}" if excluded else str(ficha["rotulo"])


def distributor_page(
    con: duckdb.DuckDBPyConnection,
    inputs: PageInputs,
    data: Mapping[str, Any],
    circuits: pd.DataFrame,
    min_uc: int,
) -> dict[str, Any]:
    """Os seis blocos da página, na ordem do contrato."""
    ficha = data["ficha"]
    dados_ate = str(data["previsao"]["dados_ate"])
    uc_total = int(inputs.network["uc_total"].sum())
    windows = series_windows(
        date.fromisoformat(dados_ate), DISTRIBUTOR_SERIES_FIRST_YEAR, inputs.missing
    )
    quality = inputs.quality
    return {
        "cabecalho": header_block(inputs.network, inputs.slug, data),
        "serie": series_block(con, inputs.hours, uc_total, windows, inputs.missing),
        "carater": {
            "periodo": character_period(ficha),
            **character_block(con, inputs.hours, inputs.durations, window_from_ficha(ficha)),
        },
        "cidades": cities_block(circuits, inputs.slug, data, min_uc),
        "dados": {
            "dados_ate": dados_ate,
            **quality["publicacao"],
            "meses_sem_dado": [m.isoformat() for m in sorted(inputs.missing)],
            "por_ano": quality["por_ano"],
            "acerto_municipio": quality["acerto_municipio"],
        },
        "modelo": dict(inputs.model),
    }


def with_pages(data: Mapping[str, Any], pages: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    """Cópia de `data` com `pagina` em cada distribuidora; a entrada não muda."""
    out = copy.deepcopy(dict(data))
    for item in out["distribuidoras"]:
        slug = item["codigo"]
        if slug not in pages:
            raise KeyError(f"Sem página para a distribuidora {slug}.")
        item["pagina"] = copy.deepcopy(dict(pages[slug]))
    return out
