"""B3 e M1: variáveis só do `as_of`, tetos separados e avaliação com `ml=True`."""

from datetime import date, timedelta

import lightgbm as lgb
import numpy as np
import pandas as pd
import pytest

from risco_energia_ce.modeling.evaluation import evaluate_baselines, ml_models_for
from risco_energia_ce.modeling.ml_models import (
    feature_frame,
    fit_m1,
    fit_predict,
    predict_booster,
    window_feature_frame,
    with_indicators,
)


def panel(days: int = 120, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    start = date(2025, 11, 1)
    rows = []
    for c, rate in (("A", 0.4), ("B", 0.05), ("C", 0.2)):
        for i in range(days):
            d = start + timedelta(days=i)
            y = int(rng.random() < rate)
            rows.append(
                {
                    "alimentador": c,
                    "dia": d,
                    "mes_do_ano": d.month,
                    "dia_semana": d.isoweekday(),
                    "y_k100": y,
                    "y_k1000": int(y and rng.random() < 0.3),
                    "op_pos_k100": int(rate * 60),
                    "op_pos_k1000": int(rate * 20),
                    "op_dias": 60,
                    "op_dias_qualquer": int(rate * 90),
                    "op_dias_90": 60,
                    "op_pos_k100_90": int(rate * 60),
                    "op_dias_mes_ano_ant": 0,
                    "op_pos_k100_mes_ano_ant": 0,
                    "or_pos_k100": int(rate * 90),
                    "or_pos_k1000": int(rate * 30),
                    "or_dias": 90,
                    "or_dias_qualquer": int(rate * 120),
                    "or_pos_k100_7d": int(rate * 7),
                    "or_y_ontem": None if i == 0 else y,
                    "log_uc": np.log1p(1000 * (rate + 0.1)),
                    "comprimento_km": 10.0,
                    "envoltoria_km2": 5.0,
                    "frac_urbano": 0.5,
                    "n_transformadores": 30,
                    "op_chuva_max_d1": rng.gamma(0.5, 5),
                    "op_chuva_max_3d": None,
                    "or_chuva_max_d1": rng.gamma(0.5, 5),
                    "or_chuva_max_3d": 3.0,
                    "teto_max_janela": rng.gamma(0.5, 5),
                    "vento_pct_d1": rng.random(),
                    "teto_vento_pct_d0": rng.random(),
                }
            )
    return pd.DataFrame(rows)


def test_feature_frame_flags_missing_and_keeps_ceiling_apart() -> None:
    p = panel(10)
    f = feature_frame(p, "operacional", "y_k100", p0=0.1)
    assert "teto_vento_pct_d0" not in f and "y_ontem" not in f
    assert f["taxa_mes_ano_ant_ausente"].eq(1).all() and f["taxa_mes_ano_ant"].eq(0).all()
    assert f["log_chuva_3d_ausente"].eq(1).all()
    assert f.notna().all().all() and str(f.dtypes.iloc[0]) == "float32"
    g = feature_frame(p, "oraculo", "y_k100", p0=0.1, ceiling=True)
    assert {"y_ontem", "pos_7d", "teto_vento_pct_d0", "teto_log_chuva_janela"} <= set(g)


def test_fit_predict_returns_probabilities() -> None:
    p = panel(60)
    x = feature_frame(p, "operacional", "y_k100", p0=0.2)
    for model in ("B3", "M1"):
        proba = fit_predict(model, x, p["y_k100"], x)
        assert proba.shape == (len(p),) and ((proba >= 0) & (proba <= 1)).all()
    with pytest.raises(ValueError):
        fit_predict("X9", x, p["y_k100"], x)


def test_evaluate_with_ml_adds_models_only_on_primary_label() -> None:
    assert ml_models_for("operacional", "y_k1000", True) == ()
    assert ml_models_for("oraculo", "y_k100", True) == ("B3", "M1")
    assert ml_models_for("operacional", "y_k100", True, has_ceiling=False) == ("B3", "M1")
    r = evaluate_baselines(panel(), months=(date(2026, 2, 1),), bootstrap_reps=5, ml=True)
    op = r["resultados"]["operacional/y_k100"]["validacao"]
    assert {"B3", "M1", "B3T", "M1T"} <= set(op)
    assert "B3" not in r["resultados"]["operacional/y_k1000"]["validacao"]


def test_window_features_drop_weekday_and_weather_and_add_h3() -> None:
    p = panel(10)
    p["op_chuva_max_d1"], p["op_chuva_max_3d"], p["vento_pct_d1"] = 1.0, 2.0, 0.5
    f = window_feature_frame(p, "operacional", "y_k100", 0.1, np.linspace(0, 1, len(p)))
    assert not any(c.startswith(("dia_semana_", "log_chuva", "vento")) for c in f.columns)
    assert f["h3_janela"].iloc[-1] == pytest.approx(1.0)
    assert {"taxa_b1", "log_uc", "mes_sen", "mes_cos"} <= set(f.columns)


def test_with_indicators_uses_the_first_level_as_reference() -> None:
    x = pd.DataFrame({"a": [1.0, 2.0, 3.0]}, index=[10, 11, 12])
    out = with_indicators(x, pd.Series(["b", "a", "c"], index=x.index), ["a", "b", "c"])
    assert list(out.columns) == ["a", "ind_b", "ind_c"]
    assert out["ind_b"].tolist() == [1.0, 0.0, 0.0] and out["ind_c"].tolist() == [0.0, 0.0, 1.0]
    assert list(x.columns) == ["a"]  # não altera a entrada


def _synthetic_m1() -> tuple[pd.DataFrame, pd.Series, pd.DataFrame]:
    """2000 linhas de treino e 300 de previsão, 6 colunas float32, como as de J1."""
    rng = np.random.default_rng(7)

    def frame(n: int) -> pd.DataFrame:
        return pd.DataFrame({f"v{i}": rng.normal(size=n).astype(np.float32) for i in range(6)})

    x, x_eval = frame(2000), frame(300)
    y = pd.Series((x["v0"] + 0.5 * x["v1"] + rng.normal(size=2000) > 0.8).astype(int))
    return x, y, x_eval


def test_booster_predicts_exactly_like_fit_predict() -> None:
    x, y, x_eval = _synthetic_m1()
    assert np.array_equal(predict_booster(fit_m1(x, y), x_eval), fit_predict("M1", x, y, x_eval))


def test_booster_text_round_trip_predicts_the_same() -> None:
    x, y, x_eval = _synthetic_m1()
    b = fit_m1(x, y)
    again = lgb.Booster(model_str=b.model_to_string())
    assert np.array_equal(predict_booster(again, x_eval), predict_booster(b, x_eval))
