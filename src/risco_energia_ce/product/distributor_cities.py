"""Bloco C da página da distribuidora (as cidades) e o cabeçalho.

As cidades vêm da ficha publicada: só os circuitos da distribuidora em municípios com ficha
entram, e a média é a da área dela (Σ horas-consumidor / Σ consumidores). Cada cidade aparece
pela razão entre as horas dela e essa média, em três faixas. Um grupo pequeno de consumidores
fica oculto (o número oscila demais), mas continua na média.
"""

from collections.abc import Mapping
from typing import Any

import pandas as pd

# Razão cidade / média da distribuidora: abaixo de 0,8 é "abaixo", acima de 1,25 é "acima".
CITY_BANDS = (0.8, 1.25)
HOURS_DIGITS = 1
RATIO_DIGITS = 2


def _band(ratio: float) -> str:
    low, high = CITY_BANDS
    if ratio < low:
        return "abaixo"
    if ratio > high:
        return "acima"
    return "perto"


def _distributor_cities(slug: str, data: Mapping[str, Any]) -> dict[str, bool]:
    """Código → se a cidade é dividida com outra distribuidora, para as cidades com ficha."""
    return {
        str(m["codigo"]): len(m["distribuidoras"]) > 1
        for m in data["municipios"]
        if slug in m["distribuidoras"]
    }


def _without_sheet(slug: str, data: Mapping[str, Any]) -> list[dict[str, Any]]:
    return [
        {"codigo": str(m["codigo"]), "motivo": m["motivo"]}
        for m in data.get("sem_ficha") or ()
        if slug in (m.get("distribuidoras") or ())
    ]


def cities_block(
    circuits: pd.DataFrame, slug: str, data: Mapping[str, Any], min_uc: int
) -> dict[str, Any]:
    """Bloco `cidades` da página: `{"media_horas", "linhas", "sem_ficha"}`."""
    shared = _distributor_cities(slug, data)
    codes = circuits["municipio_ibge"].astype("string")
    mine = circuits[
        (circuits["distribuidora"] == slug) & codes.isin(list(shared)) & (circuits["uc_total"] > 0)
    ]
    sem_ficha = _without_sheet(slug, data)
    total_uc = float(mine["uc_total"].sum())
    if mine.empty or total_uc <= 0:
        return {"media_horas": None, "linhas": [], "sem_ficha": sem_ficha}

    mean = float(mine["uc_horas"].sum()) / total_uc
    by_city = (
        mine.assign(codigo=codes[mine.index])
        .groupby("codigo", sort=True)[["uc_total", "uc_horas"]]
        .sum()
    )
    linhas: list[dict[str, Any]] = []
    for code, row in by_city.iterrows():
        code = str(code)
        if row["uc_total"] < min_uc:
            linhas.append({"codigo": code, "oculto": True, "dividida": shared[code]})
            continue
        hours = float(row["uc_horas"]) / float(row["uc_total"])
        ratio = hours / mean if mean > 0 else None
        linhas.append(
            {
                "codigo": code,
                "horas": round(hours, HOURS_DIGITS),
                "razao": round(ratio, RATIO_DIGITS) if ratio is not None else None,
                "faixa": _band(ratio) if ratio is not None else None,
                "dividida": shared[code],
            }
        )
    return {"media_horas": round(mean, HOURS_DIGITS), "linhas": linhas, "sem_ficha": sem_ficha}


def header_block(network: pd.DataFrame, slug: str, data: Mapping[str, Any]) -> dict[str, Any]:
    """Cabeçalho da página: tamanho da rede (uma linha por circuito) e as cidades."""
    shared = _distributor_cities(slug, data)
    return {
        "circuitos": len(network),
        "consumidores": int(network["uc_total"].sum()),
        "cidades_com_ficha": len(shared),
        "cidades_sem_ficha": len(_without_sheet(slug, data)),
        "cidades_divididas": sum(shared.values()),
    }
