"""Meses sem dado: mês vazio entre meses publicados conta; mês fraco real e mês final não."""

from datetime import date
from pathlib import Path

import duckdb
import pytest

from risco_energia_ce.validation.month_gaps import (
    gap_summary,
    missing_months,
    month_shares,
    monthly_counts,
    read_period,
)


def test_month_without_trechos_is_missing_and_weak_month_is_not() -> None:
    monthly = {date(2022, m, 1): 1000 for m in range(1, 13) if m != 6}
    monthly[date(2022, 4, 1)] = 450  # mês fraco real: 45% da mediana
    monthly.update({date(2026, m, 1): 900 for m in (1, 2, 3, 4, 5, 6, 7, 8, 10)})
    assert missing_months(monthly) == [date(2022, 6, 1), date(2026, 9, 1)]
    assert month_shares(monthly)[date(2022, 4, 1)] == pytest.approx(0.45)
    summary = gap_summary(monthly)
    assert summary["meses_sem_dado"] == ["2022-06-01", "2026-09-01"]
    assert summary["mes_real_mais_fraco"] == {
        "mes": "2022-04-01",
        "trechos": 450,
        "parcela_da_mediana": pytest.approx(0.45),
    }


def test_months_after_the_last_published_month_are_not_gaps() -> None:
    monthly = {date(2026, m, 1): 1000 for m in range(1, 11)}
    monthly[date(2026, 11, 1)] = 30  # mês final ainda em publicação (D-047)
    assert missing_months(monthly) == []


def test_monthly_counts_and_read_period(tmp_path: Path) -> None:
    con = duckdb.connect()
    path = tmp_path / "t.parquet"
    con.execute(
        "COPY (SELECT * FROM (VALUES (TIMESTAMP '2025-01-31 23:00'), "
        "(TIMESTAMP '2025-02-01 00:10'), (TIMESTAMP '2025-02-15 08:00'), "
        f"(TIMESTAMP '2017-12-31 10:00')) v(inicio)) TO '{path.as_posix()}' (FORMAT parquet)"
    )
    start, end = read_period(date(2018, 1, 1), date(2026, 10, 1))
    assert (start, end) == (date(2018, 1, 1), date(2027, 1, 1))
    assert monthly_counts(con, path, start, end) == {date(2025, 1, 1): 1, date(2025, 2, 1): 2}
