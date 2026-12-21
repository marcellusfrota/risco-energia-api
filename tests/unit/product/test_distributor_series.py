from collections.abc import Sequence
from datetime import date, datetime
from typing import Any

import duckdb
import pytest

from risco_energia_ce.product.distributor_inputs import Window
from risco_energia_ce.product.distributor_series import series_block, series_windows

UNPLANNED = "nao_programada"
PLANNED = "programada"
SEM = {
    "sem_expurgo": 1.0,
    "dia_critico": 0.0,
    "emergencia": 0.0,
    "origem_externa": 0.0,
    "outros": 0.0,
}


def _hours(con: duckdb.DuckDBPyConnection, rows: Sequence[tuple[Any, ...]]) -> str:
    """Tabela `h` no formato de `hours_sql`: (hora, classe, expurgo, afetados, uc_horas, trechos)."""
    con.execute(
        "CREATE OR REPLACE TABLE h (hora TIMESTAMP, classe VARCHAR, expurgo VARCHAR, "
        "afetados BIGINT, uc_horas DOUBLE, trechos BIGINT)"
    )
    if rows:
        con.executemany("INSERT INTO h VALUES (?, ?, ?, ?, ?, ?)", list(rows))
    return "h"


def test_windows_for_october_with_gaps() -> None:
    w = series_windows(date(2026, 10, 31), 2018, [date(2022, 6, 1), date(2026, 9, 1)])
    assert [y for y, _ in w.years] == list(range(2018, 2026))
    assert w.years[0][1] == Window(date(2018, 1, 1), date(2019, 1, 1))
    assert w.current == Window(date(2026, 1, 1), date(2026, 11, 1), (date(2026, 9, 1),))
    assert w.previous == Window(date(2025, 1, 1), date(2025, 11, 1), (date(2025, 9, 1),))
    assert w.gap_months == (9,) and w.label == "janeiro a outubro" and w.recent_year == 2026


def test_windows_edges() -> None:
    full = series_windows(date(2025, 12, 31), 2018, [])
    assert full.current is None and full.previous is None and full.label is None
    assert full.recent_year is None and full.years[-1][0] == 2025
    assert series_windows(date(2026, 1, 31), 2018, []).label == "janeiro"
    assert series_windows(date(2026, 10, 15), 2018, []).label == "janeiro a setembro"


def test_series_numbers_and_flags() -> None:
    con = duckdb.connect()
    h = _hours(
        con,
        [
            (datetime(2025, 3, 10, 8), UNPLANNED, "sem_expurgo", 50, 300.0, 1),
            (datetime(2025, 11, 5, 8), UNPLANNED, "sem_expurgo", 30, 200.0, 1),
            (datetime(2025, 4, 1, 8), PLANNED, "sem_expurgo", 90, 900.0, 1),
            (datetime(2026, 2, 1, 8), UNPLANNED, "sem_expurgo", 10, 100.0, 1),
        ],
    )
    missing = [date(2025, 6, 1)]
    b = series_block(con, h, 100, series_windows(date(2026, 10, 31), 2025, missing), missing)
    assert b["anos"] == [
        {
            "ano": 2025,
            "horas": 5.0,
            "interrupcoes": 0.8,
            "meses_sem_dado": ["2025-06-01"],
            "piores_dias_parcela": 1.0,
            "expurgo": SEM,
        }
    ]
    # novembro de 2025 fica fora do "anterior", que vai de janeiro a outubro
    assert b["recente"] == {
        "ano": 2026,
        "rotulo": "janeiro a outubro",
        "meses_fora": [6],
        "atual": {"horas": 1.0, "interrupcoes": 0.1, "expurgo": SEM},
        "anterior": {"ano": 2025, "horas": 3.0, "interrupcoes": 0.5, "expurgo": SEM},
    }


def test_previous_year_gap_leaves_both_sides() -> None:
    con = duckdb.connect()
    h = _hours(
        con,
        [
            (datetime(2025, 3, 2, 8), UNPLANNED, "sem_expurgo", 40, 400.0, 1),
            (datetime(2025, 5, 2, 8), UNPLANNED, "sem_expurgo", 20, 200.0, 1),
            (datetime(2026, 3, 2, 8), UNPLANNED, "dia_critico", 70, 700.0, 1),
            (datetime(2026, 5, 2, 8), UNPLANNED, "sem_expurgo", 10, 100.0, 1),
        ],
    )
    missing = [date(2025, 3, 1)]
    windows = series_windows(date(2026, 10, 31), 2025, missing)
    assert windows.gap_months == (3,)
    assert windows.current == Window(date(2026, 1, 1), date(2026, 11, 1), (date(2026, 3, 1),))
    recente = series_block(con, h, 100, windows, missing)["recente"]
    assert recente["meses_fora"] == [3]
    assert recente["atual"] == {"horas": 1.0, "interrupcoes": 0.1, "expurgo": SEM}
    assert recente["anterior"] == {"ano": 2025, "horas": 2.0, "interrupcoes": 0.2, "expurgo": SEM}


def test_year_without_rows_has_no_numbers() -> None:
    con = duckdb.connect()
    h = _hours(con, [(datetime(2025, 3, 10, 8), UNPLANNED, "sem_expurgo", 50, 300.0, 1)])
    b = series_block(con, h, 100, series_windows(date(2025, 12, 31), 2024, []), [])
    assert b["recente"] is None
    assert b["anos"][0] == {
        "ano": 2024,
        "horas": None,
        "interrupcoes": None,
        "meses_sem_dado": [],
        "piores_dias_parcela": None,
        "expurgo": None,
    }
    assert b["anos"][1]["horas"] == 3.0


def test_uc_total_must_be_positive() -> None:
    con = duckdb.connect()
    h = _hours(con, [])
    with pytest.raises(ValueError, match="uc_total"):
        series_block(con, h, 0, series_windows(date(2025, 12, 31), 2025, []), [])
