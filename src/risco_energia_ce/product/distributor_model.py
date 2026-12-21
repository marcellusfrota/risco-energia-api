"""Bloco D da página da distribuidora: o modelo do produto no teste final (item 13).

Os critérios e os limites são os do gate, gravados no holdout travado. No Ceará, a única
distribuidora é o estado inteiro (`horizontes.resultados`); em SP, cada distribuidora foi
medida sozinha (`por_distribuidora`). A página mostra o valor e o limite de cada critério.
"""

from collections.abc import Mapping
from typing import Any

from risco_energia_ce.modeling.holdout import PRIMARY_KEY
from risco_energia_ce.product.distributors import HORIZONS, gate_checks


def _product_model(holdout: Mapping[str, Any], horizon: str) -> str:
    return str(holdout["configuracao"]["modelos_produto"][horizon])


def state_validations(holdout: Mapping[str, Any]) -> dict[str, Mapping[str, Any]]:
    """Métricas do modelo do produto no estado inteiro, por horizonte (caminho do Ceará)."""
    results = holdout["horizontes"]["resultados"]
    return {
        h: results[PRIMARY_KEY.format(horizon=h)]["validacao"][_product_model(holdout, h)]
        for h in HORIZONS
    }


def distributor_validations(holdout: Mapping[str, Any], slug: str) -> dict[str, Mapping[str, Any]]:
    """Métricas do modelo do produto na distribuidora, por horizonte (caminho de SP)."""
    return {
        h: holdout["por_distribuidora"][h][slug]["validacao"][_product_model(holdout, h)]
        for h in HORIZONS
    }


def model_block(
    holdout: Mapping[str, Any], validations: Mapping[str, Mapping[str, Any]]
) -> dict[str, Any]:
    """Bloco `modelo` da página: `{horizonte: {"modelo", "criterios"}}`."""
    criteria = holdout["gate"]["criterios"]
    return {
        h: {
            "modelo": _product_model(holdout, h),
            "criterios": gate_checks(validations[h], criteria, h),
        }
        for h in HORIZONS
    }
