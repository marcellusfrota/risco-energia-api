"""Prevalência por janela: dia, semana ISO e mês, com universo de circuitos com registro."""

from datetime import date
from pathlib import Path

import duckdb
import pandas as pd

from risco_energia_ce.validation.window_prevalence import window_bounds, window_prevalence


def test_window_bounds_keep_only_complete_windows() -> None:
    start, end = date(2025, 1, 1), date(2025, 3, 1)
    assert len(window_bounds(start, end, "dia")) == 59
    weeks = window_bounds(start, end, "semana")
    assert weeks[0] == (date(2025, 1, 6), date(2025, 1, 13))  # 1ª segunda-feira
    assert weeks[-1][1] <= end
    assert window_bounds(start, end, "mes") == [
        (date(2025, 1, 1), date(2025, 2, 1)),
        (date(2025, 2, 1), date(2025, 3, 1)),
    ]


def test_window_prevalence_counts_relevant_days_per_window(tmp_path: Path) -> None:
    path = tmp_path / "t.parquet"
    pd.DataFrame(
        {
            # A: dois trechos no mesmo dia somam 100 (relevante); B: só 99; C: só programada.
            "alimentador": ["A", "A", "B", "C"],
            "classe": ["nao_programada", "nao_programada", "nao_programada", "programada"],
            "afetados": [60, 40, 99, 500],
            "inicio": pd.to_datetime(
                ["2025-01-07 08:00", "2025-01-07 20:00", "2025-01-08 00:00", "2025-01-09 00:00"]
            ),
        }
    ).to_parquet(path)

    result = window_prevalence(
        duckdb.connect(), {"x": path}, date(2025, 1, 1), date(2025, 3, 1), k=100
    )

    assert result["circuitos"] == 3
    month = result["janelas"]["mes"]
    assert (month["janelas"], month["circuito_janelas"], month["positivas"]) == (2, 6, 1)
    assert month["circuitos_nunca"] == 2
    assert result["janelas"]["dia"]["positivas"] == 1
    assert result["janelas"]["semana"]["positivas"] == 1


def test_window_prevalence_keeps_distributors_apart(tmp_path: Path) -> None:
    frame = pd.DataFrame(
        {
            "alimentador": ["A"],
            "classe": ["nao_programada"],
            "afetados": [100],
            "inicio": pd.to_datetime(["2025-01-07"]),
        }
    )
    a, b = tmp_path / "a.parquet", tmp_path / "b.parquet"
    frame.to_parquet(a)
    frame.to_parquet(b)
    result = window_prevalence(
        duckdb.connect(), {"a": a, "b": b}, date(2025, 1, 1), date(2025, 2, 1), k=100
    )
    assert result["circuitos"] == 2  # o mesmo código em duas distribuidoras são dois circuitos
