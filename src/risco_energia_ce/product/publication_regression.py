"""Comparação de duas publicações da API, campo a campo.

O esquema 3 só acrescenta `dados.distribuidoras[*].pagina`. Todo o resto da publicação
precisa sair igual ao da versão anterior; qualquer diferença fora desses campos é defeito.
"""

import copy
from collections.abc import Mapping
from typing import Any

from risco_energia_ce.validation.regression import json_differences

IGNORED_TOP_LEVEL = ("gerado_em", "versao_esquema")


def _comparable(publication: Mapping[str, Any]) -> dict[str, Any]:
    doc = copy.deepcopy(dict(publication))
    for key in IGNORED_TOP_LEVEL:
        doc.pop(key, None)
    data = doc.get("dados")
    if isinstance(data, dict):
        for distributor in data.get("distribuidoras") or []:
            if isinstance(distributor, dict):
                distributor.pop("pagina", None)
    return doc


def publication_differences(before: Mapping[str, Any], after: Mapping[str, Any]) -> list[str]:
    """Caminhos que mudaram entre duas publicações, fora da versão, da data e das páginas.

    Números de ponto flutuante aceitam o desvio relativo da regressão (`RTOL`).
    """
    different, _ = json_differences(_comparable(before), _comparable(after))
    return different
