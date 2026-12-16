"""Chance J1D ao vivo de SP (D-052, D-054 §5.5): histórico sem meses sem dado."""

from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from risco_energia_ce.errors import DataSchemaError
from risco_energia_ce.modeling.baselines import HISTORY_COLUMNS
from risco_energia_ce.product.region_forecast import region_forecast_live, region_target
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
