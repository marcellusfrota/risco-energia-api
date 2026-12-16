"""Publicação do CE no esquema 2 (D-054 §5.6): os campos novos, sem mexer nos números.

O CE tem uma distribuidora, 12 meses de ficha e nenhuma nota (o gate F1 do CE avaliou o
estado inteiro com uma distribuidora). As 16 cidades sem ficha têm 100% dos trechos de 2026
localizáveis e com geometria (medido em 2026-12-16): o motivo sai `atendida_por_vizinhos`.
"""

from collections.abc import Mapping
from datetime import date
from typing import Any

import pandas as pd

from risco_energia_ce.product.distributors import distributor_catalog
from risco_energia_ce.product.without_sheet import without_sheet
from risco_energia_ce.regions import CE


def _months(start: date, end: date) -> int:
    return (end.year - start.year) * 12 + end.month - start.month


def ce_state_data(
    data: Mapping[str, Any], names: Mapping[str, str], localizable: pd.DataFrame
) -> dict[str, Any]:
    """`data` do CE (`assemble_site`) com os campos do esquema 2; `data` não é alterado.

    `names`: código IBGE → nome. `localizable`: o quadro de `localizable_by_municipality`.
    """
    slug = CE.distributors[0].slug
    ficha = data["ficha"]
    start = date.fromisoformat(ficha["inicio"])
    end = date.fromisoformat(ficha["fim_exclusivo"])
    out = dict(data)
    out["uf"] = {"sigla": CE.code.upper(), "nome": CE.name}
    out["ficha"] = {
        **ficha,
        "meses": _months(start, end),
        "meses_fora": [],
        "meses_fora_rotulo": None,
    }
    out["distribuidoras"] = distributor_catalog(CE, None)
    out["municipios"] = [
        {
            **m,
            "distribuidoras": [slug],
            "lista_circuitos": [{**c, "distribuidora": slug} for c in m["lista_circuitos"]],
        }
        for m in data["municipios"]
    ]
    out["sem_ficha"] = without_sheet(names, {m["codigo"] for m in data["municipios"]}, localizable)
    return out
