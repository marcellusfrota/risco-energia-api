"""O ajuste do modelo de chance, separado da previsão (D-054 §5.8).

Tudo o que a previsão de uma janela nova precisa do treino: a taxa base, os fatores do mês e,
conforme o modelo, as faixas de calibração (H4) ou o LightGBM (J1 no CE, J1D em SP). Guardado,
ele evita treinar de novo nos dias em que os dados não mudaram (`product/fit_store.py`).
"""

from dataclasses import dataclass, field

import lightgbm as lgb
import pandas as pd

from risco_energia_ce.errors import DataSchemaError


class FitMismatchError(DataSchemaError):
    """O ajuste não serve para estas entradas (outro modelo, outras variáveis ou distribuidoras)."""


@dataclass(frozen=True)
class LiveFit:
    model: str  # "H4" ou "J1" (CE); "J1D" (SP)
    p0: float  # prevalência do treino
    factors: dict[int, float]  # fator de cada mês do ano
    edges: tuple[float, ...] = ()  # H4: limites das faixas de calibração
    prob: tuple[float, ...] = ()  # H4: probabilidade de cada faixa
    booster: lgb.Booster | None = field(default=None, compare=False)  # J1 e J1D
    features: tuple[str, ...] = ()  # J1 e J1D: colunas do treino, na ordem
    levels: tuple[str, ...] = ()  # J1D: distribuidoras; a primeira é a referência


def check_features(fit: LiveFit, x: pd.DataFrame) -> lgb.Booster:
    """O LightGBM do ajuste, se ele existe e foi treinado com as colunas de `x`, na mesma ordem."""
    if fit.booster is None:
        raise FitMismatchError(f"O ajuste {fit.model} não tem o LightGBM.")
    if tuple(x.columns) != fit.features:
        raise FitMismatchError(
            f"Variáveis da previsão {list(x.columns)} diferem das do ajuste {list(fit.features)}."
        )
    return fit.booster
