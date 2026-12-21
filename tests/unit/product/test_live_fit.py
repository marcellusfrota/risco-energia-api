"""O ajuste do modelo de chance e a checagem das variáveis da previsão."""

import numpy as np
import pandas as pd
import pytest

from risco_energia_ce.modeling.ml_models import fit_m1
from risco_energia_ce.product.live_fit import FitMismatchError, LiveFit, check_features


def _fit() -> LiveFit:
    rng = np.random.default_rng(0)
    x = pd.DataFrame({"a": rng.normal(size=400), "b": rng.normal(size=400)})
    y = pd.Series((x["a"] > 0).astype(int))
    return LiveFit(
        model="J1",
        p0=0.1,
        factors=dict.fromkeys(range(1, 13), 1.0),
        booster=fit_m1(x, y),
        features=("a", "b"),
    )


def test_check_features_refuses_other_columns_or_no_booster() -> None:
    fit = _fit()
    check_features(fit, pd.DataFrame({"a": [0.0], "b": [1.0]}))
    with pytest.raises(FitMismatchError):
        check_features(fit, pd.DataFrame({"b": [1.0], "a": [0.0]}))
    with pytest.raises(FitMismatchError):
        check_features(
            LiveFit(model="J1", p0=0.1, factors={}, features=("a", "b")),
            pd.DataFrame({"a": [0.0], "b": [1.0]}),
        )
