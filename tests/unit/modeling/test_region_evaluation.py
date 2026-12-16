"""Avaliação do estado: universos, recorte por distribuidora, J1D e trava do holdout."""

from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from risco_energia_ce.modeling.protocol import HoldoutLockedError
from risco_energia_ce.modeling.region_evaluation import evaluate_region
from risco_energia_ce.modeling.region_windows import region_daily, region_windows
from tests.unit.modeling.test_horizons import panel, with_ml_columns


def inputs(tmp: Path, days: int) -> tuple[pd.DataFrame, dict[str, pd.DataFrame]]:
    """Distribuidora "x" com A (publicado) e B; "y" com C e junho de 2026 sem dado."""
    panels = {}
    for slug, circuits in (("x", {"A": 0.4, "B": 0.05}), ("y", {"C": 0.2})):
        p = with_ml_columns(panel(date(2025, 11, 1), days, circuits))
        p["ativo_desde"] = date(2025, 11, 1)
        panels[slug] = tmp / f"{slug}.parquet"
        p.to_parquet(panels[slug], index=False)
    missing = {"y": [date(2026, 6, 1)]}
    windows = {h: region_windows(panels, h, {"x": {"A"}}, missing) for h in ("semana", "mes")}
    return region_daily(panels, missing), windows


def test_universes_distributors_and_variant(tmp_path: Path) -> None:
    daily, windows = inputs(tmp_path, 270)  # até 28/07/2026
    r = evaluate_region(daily, windows, (date(2026, 6, 1),), ["x", "y"], bootstrap_reps=5)
    key = "semana/operacional/y_k100"
    # Semanas de junho: A (publicado) e B; C fica fora (junho de "y" sem dado).
    assert r["universos"]["publicado"]["resultados"][key]["validacao"]["J1"]["janelas"] == 4
    assert r["universos"]["estado"]["resultados"][key]["validacao"]["J1"]["janelas"] == 8
    assert set(r["universos"]["estado"]["resultados"][key]["validacao"]) == {
        "B0",
        "H1",
        "H2",
        "H3",
        "H4",
        "J1",
        "J1D",
    }
    assert set(r["por_distribuidora"]["semana"]) == {"x"}
    assert set(r["J1D_vs_J1"]) == {"semana", "mes"}
    with pytest.raises(HoldoutLockedError):
        evaluate_region(daily, windows, (date(2026, 7, 1),), ["x", "y"], bootstrap_reps=5)
