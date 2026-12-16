"""Período da ficha de SP (D-054 §5.4) e "dados até" por competência."""

from datetime import date
from pathlib import Path

import duckdb
import pytest

from risco_energia_ce.errors import DataSchemaError
from risco_energia_ce.product.region_period import (
    competence_until,
    month_label,
    sheet_meta,
    sheet_months,
)
from risco_energia_ce.profiling.columns import quote_literal

MISSING = {
    "cpfl_piratininga": (date(2022, 6, 1), date(2024, 10, 1), date(2026, 9, 1)),
    "enel_sp": (),
}
FLOOR = date(2026, 1, 1)


def _extract(path: Path, months: list[tuple[int, int]]) -> Path:
    con = duckdb.connect()
    values = ", ".join(f"({y}, {m})" for y, m in months)
    con.execute(
        f"COPY (SELECT * FROM (VALUES {values}) v(AnoCompetencia, MesCompetencia)) "
        f"TO {quote_literal(path.as_posix())} (FORMAT parquet)"
    )
    return path


def test_competence_until_is_the_last_month_all_distributors_published(tmp_path: Path) -> None:
    a = _extract(tmp_path / "a.parquet", [(2026, 9), (2026, 10)])
    b = _extract(tmp_path / "b.parquet", [(2026, 10), (2026, 11)])
    assert competence_until(duckdb.connect(), [a, b]) == date(2026, 10, 31)


def test_competence_until_handles_december(tmp_path: Path) -> None:
    a = _extract(tmp_path / "a.parquet", [(2026, 12)])
    assert competence_until(duckdb.connect(), [a]) == date(2026, 12, 31)


def test_competence_until_rejects_an_empty_extract(tmp_path: Path) -> None:
    con = duckdb.connect()
    empty = tmp_path / "vazio.parquet"
    con.execute(
        "COPY (SELECT 1 AS AnoCompetencia, 1 AS MesCompetencia WHERE false) "
        f"TO {quote_literal(empty.as_posix())} (FORMAT parquet)"
    )
    with pytest.raises(DataSchemaError, match=r"vazio\.parquet"):
        competence_until(con, [empty])


def test_today_nine_months_without_september() -> None:
    s = sheet_months(date(2026, 10, 31), MISSING, FLOOR)
    assert (s.start, s.end) == (date(2026, 1, 1), date(2026, 11, 1))
    assert len(s.months) == 9 and date(2026, 9, 1) not in s.months
    assert s.excluded == (date(2026, 9, 1),)


def test_with_december_eleven_months() -> None:
    s = sheet_months(date(2026, 12, 31), MISSING, FLOOR)
    assert (s.start, s.end, len(s.months)) == (date(2026, 1, 1), date(2027, 1, 1), 11)


def test_twelve_full_months_once_september_leaves_the_window() -> None:
    s = sheet_months(date(2027, 9, 30), MISSING, FLOOR)
    assert (s.start, s.end) == (date(2026, 10, 1), date(2027, 10, 1))
    assert len(s.months) == 12 and s.excluded == ()


def test_incomplete_month_does_not_enter() -> None:
    s = sheet_months(date(2026, 11, 10), MISSING, FLOOR)
    assert s.end == date(2026, 11, 1)


def test_without_floor_it_is_the_last_twelve_months() -> None:
    s = sheet_months(date(2026, 9, 30), {}, None)
    assert (s.start, s.end, len(s.months)) == (date(2025, 10, 1), date(2026, 10, 1), 12)


def test_sheet_meta_adds_months_and_excluded_months() -> None:
    s = sheet_months(date(2026, 10, 31), MISSING, FLOOR)
    meta = sheet_meta(s, (date(2018, 1, 1), date(2026, 1, 1)), date(2026, 10, 31))
    ficha = meta["ficha"]
    assert ficha["rotulo"] == "janeiro a outubro de 2026"
    assert ficha["meses"] == 9
    assert ficha["meses_fora"] == ["2026-09-01"]
    assert ficha["meses_fora_rotulo"] == "setembro de 2026"
    assert ficha["retido_rotulo"] is None
    assert meta["perfil_meses"] == {"anos": 8, "rotulo": "2018 a 2025"}


def test_month_label() -> None:
    assert month_label(date(2026, 3, 1)) == "março de 2026"
