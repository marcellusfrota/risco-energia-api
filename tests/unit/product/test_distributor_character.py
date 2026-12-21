from collections.abc import Sequence
from datetime import date, datetime
from typing import Any

import duckdb
import pytest

from risco_energia_ce.product.distributor_character import (
    character_block,
    duration_profile,
    expurgo_shares,
    planned_share,
    start_hours,
    worst_days,
)
from risco_energia_ce.product.distributor_inputs import Window

W = Window(date(2026, 1, 1), date(2026, 2, 1))
UNPLANNED = "nao_programada"
PLANNED = "programada"


def _hours(con: duckdb.DuckDBPyConnection, rows: Sequence[tuple[Any, ...]]) -> str:
    """Tabela `h` no formato de `hours_sql`: (hora, classe, expurgo, afetados, uc_horas, trechos)."""
    con.execute(
        "CREATE OR REPLACE TABLE h (hora TIMESTAMP, classe VARCHAR, expurgo VARCHAR, "
        "afetados BIGINT, uc_horas DOUBLE, trechos BIGINT)"
    )
    if rows:
        con.executemany("INSERT INTO h VALUES (?, ?, ?, ?, ?, ?)", list(rows))
    return "h"


def _durations(con: duckdb.DuckDBPyConnection, rows: Sequence[tuple[Any, ...]]) -> str:
    """Tabela `d` no formato de `durations_sql`: (mes, duracao_teto_min, afetados)."""
    con.execute("CREATE OR REPLACE TABLE d (mes DATE, duracao_teto_min INTEGER, afetados BIGINT)")
    if rows:
        con.executemany("INSERT INTO d VALUES (?, ?, ?)", list(rows))
    return "d"


def _at(day: int, hour: int = 8, month: int = 1) -> datetime:
    return datetime(2026, month, day, hour)


def test_expurgo_shares_use_unplanned_customer_hours() -> None:
    con = duckdb.connect()
    h = _hours(
        con,
        [
            (_at(1), UNPLANNED, "sem_expurgo", 10, 30.0, 1),
            (_at(2), UNPLANNED, "dia_critico", 10, 60.0, 1),
            (_at(3), UNPLANNED, "emergencia", 10, 10.0, 1),
            (_at(3), PLANNED, "sem_expurgo", 10, 500.0, 1),
        ],
    )
    shares = expurgo_shares(con, h, W)
    assert shares == {
        "sem_expurgo": 0.3,
        "dia_critico": 0.6,
        "emergencia": 0.1,
        "origem_externa": 0.0,
        "outros": 0.0,
    }
    assert shares is not None and list(shares) == [
        "sem_expurgo",
        "dia_critico",
        "emergencia",
        "origem_externa",
        "outros",
    ]


def test_worst_days_share_and_dates() -> None:
    con = duckdb.connect()
    h = _hours(
        con,
        [
            (_at(1, 8), UNPLANNED, "sem_expurgo", 5, 20.0, 1),
            (_at(1, 15), UNPLANNED, "dia_critico", 5, 10.0, 1),
            (_at(2), UNPLANNED, "sem_expurgo", 5, 20.0, 1),
            (_at(3), UNPLANNED, "sem_expurgo", 5, 50.0, 1),
            (_at(2), PLANNED, "sem_expurgo", 5, 900.0, 1),
        ],
    )
    assert worst_days(con, h, W, n=2) == {
        "parcela": 0.8,
        "dias": [{"data": "2026-01-03", "parcela": 0.5}, {"data": "2026-01-01", "parcela": 0.3}],
    }


def test_worst_days_tie_breaks_by_date() -> None:
    con = duckdb.connect()
    h = _hours(
        con,
        [
            (_at(5), UNPLANNED, "sem_expurgo", 1, 10.0, 1),
            (_at(2), UNPLANNED, "sem_expurgo", 1, 10.0, 1),
            (_at(9), UNPLANNED, "sem_expurgo", 1, 5.0, 1),
        ],
    )
    assert worst_days(con, h, W, n=1) == {
        "parcela": 0.4,
        "dias": [{"data": "2026-01-02", "parcela": 0.4}],
    }


def test_planned_share() -> None:
    con = duckdb.connect()
    h = _hours(
        con,
        [
            (_at(1), UNPLANNED, "sem_expurgo", 1, 100.0, 1),
            (_at(1), PLANNED, "sem_expurgo", 1, 500.0, 1),
        ],
    )
    assert planned_share(con, h, W) == round(500 / 600, 4)


def test_start_hours_weighted_by_affected() -> None:
    con = duckdb.connect()
    h = _hours(
        con,
        [
            (_at(1, 8), UNPLANNED, "sem_expurgo", 30, 1.0, 1),
            (_at(4, 20), UNPLANNED, "dia_critico", 10, 900.0, 1),
            (_at(4, 3), PLANNED, "sem_expurgo", 500, 1.0, 1),
        ],
    )
    r = start_hours(con, h, W)
    assert r is not None
    assert len(r) == 24 and r[8] == 0.75 and r[20] == 0.25 and sum(r) == pytest.approx(1)
    assert r[3] == 0.0


def test_weighted_median_and_long_shares() -> None:
    con = duckdb.connect()
    jan = date(2026, 1, 1)
    d = _durations(con, [(jan, 10, 1), (jan, 20, 1), (jan, 30, 2), (jan, 300, 1), (jan, 1500, 1)])
    assert duration_profile(con, d, W) == {
        "mediana_min": 30,
        "parcela_acima_4h": round(2 / 6, 4),
        "parcela_acima_24h": round(1 / 6, 4),
    }


def test_long_shares_are_strictly_above_the_limit() -> None:
    con = duckdb.connect()
    jan = date(2026, 1, 1)
    d = _durations(con, [(jan, 240, 1), (jan, 241, 1), (jan, 1440, 1), (jan, 1441, 1)])
    profile = duration_profile(con, d, W)
    assert profile is not None
    assert profile["parcela_acima_4h"] == 0.75 and profile["parcela_acima_24h"] == 0.25


def test_excluded_month_is_left_out() -> None:
    jan_rows = [
        (_at(1), UNPLANNED, "sem_expurgo", 30, 30.0, 1),
        (_at(2, 20), UNPLANNED, "dia_critico", 10, 70.0, 1),
        (_at(2), PLANNED, "sem_expurgo", 1, 25.0, 1),
    ]
    feb_rows = [
        (_at(10, 3, month=2), UNPLANNED, "outros", 400, 9000.0, 1),
        (_at(11, 3, month=2), PLANNED, "sem_expurgo", 1, 4000.0, 1),
    ]
    jan_d = [(date(2026, 1, 1), 15, 3), (date(2026, 1, 1), 300, 1)]
    feb_d = [(date(2026, 2, 1), 2000, 50)]
    only_jan = duckdb.connect()
    expected = character_block(only_jan, _hours(only_jan, jan_rows), _durations(only_jan, jan_d), W)
    expected_shares = expurgo_shares(only_jan, "h", W)

    con = duckdb.connect()
    h = _hours(con, jan_rows + feb_rows)
    d = _durations(con, jan_d + feb_d)
    window = Window(date(2026, 1, 1), date(2026, 3, 1), excluded=(date(2026, 2, 1),))
    assert character_block(con, h, d, window) == expected
    assert expurgo_shares(con, h, window) == expected_shares
    assert expected["duracao"] == {
        "mediana_min": 15,
        "parcela_acima_4h": 0.25,
        "parcela_acima_24h": 0.0,
    }


def test_empty_window_gives_none() -> None:
    con = duckdb.connect()
    h = _hours(con, [(_at(1, month=3), UNPLANNED, "sem_expurgo", 1, 1.0, 1)])
    d = _durations(con, [(date(2026, 3, 1), 10, 1)])
    assert expurgo_shares(con, h, W) is None
    assert worst_days(con, h, W) is None
    assert planned_share(con, h, W) is None
    assert start_hours(con, h, W) is None
    assert duration_profile(con, d, W) is None
    assert character_block(con, h, d, W) == {
        "duracao": None,
        "piores_dias": None,
        "programadas": None,
        "hora_inicio": None,
    }
