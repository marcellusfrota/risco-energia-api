"""Chance J1D ao vivo de SP (D-052, D-054 §5.5): histórico sem meses sem dado."""

from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from risco_energia_ce.errors import DataSchemaError
from risco_energia_ce.modeling.baselines import HISTORY_COLUMNS
from risco_energia_ce.product.live_fit import FitMismatchError
from risco_energia_ce.product.region_forecast import (
    recent_rows,
    region_fit_live,
    region_forecast_live,
    region_predict_live,
    region_target,
)
from tests.unit.modeling.test_horizons import panel, with_ml_columns

LAST = date(2026, 3, 30)  # 150 dias a partir de 01/11/2025


def _panel(circuits: dict[str, float], seed: int) -> pd.DataFrame:
    p = with_ml_columns(panel(date(2025, 11, 1), 150, circuits, seed=seed))
    if "y_qualquer" not in p:
        p["y_qualquer"] = p["y_k100"]
    p["ativo_desde"] = date(2025, 11, 1)
    return p


def _write(tmp: Path) -> dict[str, Path]:
    out = {}
    for seed, (slug, circuits) in enumerate((("x", {"A": 0.3, "B": 0.1}), ("y", {"C": 0.2}))):
        out[slug] = tmp / f"painel_{slug}.parquet"
        _panel(circuits, seed).to_parquet(out[slug], index=False)
    return out


def test_target_history_drops_the_missing_month() -> None:
    _, days_col = HISTORY_COLUMNS[("operacional", "y_k100")]
    p = _panel({"A": 0.3}, 0)
    full = region_target(p, "x", LAST, date(2026, 3, 31), "semana", ())
    cut = region_target(p, "x", LAST, date(2026, 3, 31), "semana", (date(2026, 2, 1),))
    assert full.loc[0, days_col] - cut.loc[0, days_col] == 28
    assert list(cut[["distribuidora", "alimentador"]].iloc[0]) == ["x", "A"]


def test_forecast_has_one_row_per_circuit_of_every_distributor(tmp_path: Path) -> None:
    panels = _write(tmp_path)
    out = region_forecast_live(
        panels, "semana", date(2026, 3, 31), LAST, {"y": (date(2026, 1, 1),)}
    )
    assert list(out.columns) == ["distribuidora", "alimentador", "probabilidade"]
    assert list(zip(out["distribuidora"], out["alimentador"], strict=True)) == [
        ("x", "A"),
        ("x", "B"),
        ("y", "C"),
    ]
    assert out["probabilidade"].between(0, 1).all()


def test_forecast_window_must_start_after_the_data(tmp_path: Path) -> None:
    with pytest.raises(DataSchemaError):
        region_forecast_live(_write(tmp_path), "semana", LAST, LAST, {})


def test_target_from_the_last_year_only_is_the_same(tmp_path: Path) -> None:
    # O alvo só usa os 365 dias até "dados até": ler só eles poupa memória (2026-12-16).
    p = with_ml_columns(panel(date(2025, 1, 1), 420, {"A": 0.3, "B": 0.1}))
    p["y_qualquer"] = p["y_k100"]
    path = tmp_path / "painel.parquet"
    p.to_parquet(path, index=False)
    until = date(2026, 2, 20)
    args = ("x", until, date(2026, 2, 23), "semana", (date(2026, 1, 1),))
    whole = region_target(pd.read_parquet(path), *args)
    recent = recent_rows(path, until)
    days = pd.to_datetime(recent["dia"])
    assert days.min() == pd.Timestamp("2025-02-21") and days.max() == pd.Timestamp(until)
    pd.testing.assert_frame_equal(region_target(recent, *args), whole)


def test_region_fit_then_predict_is_region_forecast_live(tmp_path: Path) -> None:
    panels, missing = _write(tmp_path), {"y": (date(2026, 1, 1),)}
    fit = region_fit_live(panels, "semana", LAST, missing)
    assert fit.model == "J1D" and fit.levels == ("x", "y") and "ind_y" in fit.features
    got = region_predict_live(fit, panels, "semana", date(2026, 3, 31), LAST, missing)
    want = region_forecast_live(panels, "semana", date(2026, 3, 31), LAST, missing)
    pd.testing.assert_frame_equal(got, want, check_exact=True)


def test_region_predict_refuses_an_unknown_distributor(tmp_path: Path) -> None:
    panels = _write(tmp_path)
    fit = region_fit_live({"x": panels["x"]}, "semana", LAST, {})
    with pytest.raises(FitMismatchError):
        region_predict_live(fit, panels, "semana", date(2026, 3, 31), LAST, {})
