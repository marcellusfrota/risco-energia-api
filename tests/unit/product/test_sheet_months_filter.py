"""Meses fora da ficha (D-054 §5.4): saem das horas, das interrupções e das causas."""

from datetime import date
from pathlib import Path

import duckdb
import pandas as pd

from risco_energia_ce.product.reliability import circuit_sheet, months_filter
from risco_energia_ce.product.site_data import customer_hours
from risco_energia_ce.profiling.columns import quote_literal

SEPTEMBER = (date(2026, 9, 1),)


def _files(tmp: Path) -> tuple[Path, Path]:
    con = duckdb.connect()
    trechos, geo = tmp / "t.parquet", tmp / "g.parquet"
    con.execute(
        "COPY (SELECT * FROM (VALUES "
        "('A', TIMESTAMP '2026-08-10 10:00', 'nao_programada', 100, 60.0, 'Vento', '3550308'), "
        "('A', TIMESTAMP '2026-09-10 10:00', 'nao_programada', 100, 120.0, 'Árvore', '3550308')"
        ") v(alimentador, inicio, classe, afetados, duracao_min, causa_grupo, municipio_ibge)) "
        f"TO {quote_literal(trechos.as_posix())} (FORMAT parquet)"
    )
    con.execute(
        "COPY (SELECT 'A' AS CTMT, 100 AS uc_total) "
        f"TO {quote_literal(geo.as_posix())} (FORMAT parquet)"
    )
    return trechos, geo


def test_months_filter_is_empty_without_months() -> None:
    assert months_filter("inicio", ()) == ""
    assert "DATE '2026-09-01'" in months_filter("t.inicio", SEPTEMBER)


def test_circuit_sheet_drops_excluded_months(tmp_path: Path) -> None:
    trechos, geo = _files(tmp_path)
    args = (date(2026, 1, 1), date(2026, 11, 1), date(2026, 1, 1), date(2027, 1, 1))
    full = circuit_sheet(duckdb.connect(), trechos, geo, *args)
    cut = circuit_sheet(duckdb.connect(), trechos, geo, *args, excluded_months=SEPTEMBER)
    assert full.loc[0, "uc_horas"] == 100 * 60 / 60 + 100 * 120 / 60
    assert cut.loc[0, "uc_horas"] == 100 * 60 / 60
    assert cut.loc[0, "uc_interrupcoes"] == 100


def test_customer_hours_drops_excluded_months(tmp_path: Path) -> None:
    trechos, _ = _files(tmp_path)
    mapping = pd.DataFrame({"alimentador": ["A"], "municipio_ibge": ["3550308"]})
    full = customer_hours(
        duckdb.connect(), [trechos], mapping, "2026-01-01", "2026-11-01", by="mes"
    )
    cut = customer_hours(
        duckdb.connect(),
        [trechos],
        mapping,
        "2026-01-01",
        "2026-11-01",
        by="mes",
        excluded_months=SEPTEMBER,
    )
    assert sorted(full["chave"]) == [8, 9]
    assert list(cut["chave"]) == [8]
