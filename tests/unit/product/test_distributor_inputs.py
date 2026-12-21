"""Agregados da página da distribuidora: trechos únicos, grupos de expurgo, horas e durações."""

import logging
from datetime import date, datetime
from pathlib import Path

import duckdb
import pytest

from risco_energia_ce.product.distributor_inputs import (
    EXPURGO_GROUPS,
    Window,
    durations_sql,
    expurgo_group_sql,
    hours_sql,
    materialize_aggregates,
    unique_trechos_union_sql,
    unknown_expurgo_values,
    window_from_ficha,
    write_aggregates,
)
from risco_energia_ce.profiling.columns import parquet_relation
from tests.unit.product.trechos_fixture import write_trechos


def test_expurgo_groups_cover_both_layouts() -> None:
    cases = {
        "0": "sem_expurgo",
        "6": "dia_critico",
        "3": "emergencia",
        "8": "origem_externa",
        "1": "outros",
        "4": "outros",
        None: "outros",
        "Não houve Expurgo": "sem_expurgo",
        "NAO HOUVE EXPURGO": "sem_expurgo",
        "Interrupção ocorrida em Dia Crítico": "dia_critico",
        "Interrupção em Situação de Emergência (ISE) por meio de CHI": "emergencia",
        # Visto na CPFL Santa Cruz em 2026: ISE declarada por decreto também é emergência.
        "Interrupção em Situação de Emergência (ISE) por meio de decreto": "emergencia",
        "Interrupção de origem externa ao sistema de distribuição": "origem_externa",
        "Suspensão por inadimplemento do consumidor": "outros",
    }
    con = duckdb.connect()
    con.execute("CREATE TABLE e (expurgo VARCHAR)")
    con.executemany("INSERT INTO e VALUES (?)", [(v,) for v in cases])
    rows = con.execute(f"SELECT expurgo, {expurgo_group_sql('expurgo')} FROM e").fetchall()
    assert dict(rows) == cases
    assert set(cases.values()) <= set(EXPURGO_GROUPS)


def test_unknown_expurgo_values_list_only_what_no_group_expects(tmp_path: Path) -> None:
    con = duckdb.connect()
    t = write_trechos(
        con,
        tmp_path / "t.parquet",
        [
            {"inicio": "2026-01-10", "expurgo": "Não houve Expurgo"},
            {"inicio": "2026-01-11", "expurgo": "Suspensão por inadimplemento do consumidor"},
            {"inicio": "2025-01-12", "expurgo": "7"},
            # Grafia nova, sem os parênteses: cai em "outros" e tem de aparecer.
            {"inicio": "2026-02-01", "expurgo": "Interrupcao em situacao de emergencia - ISE"},
            {"inicio": "2026-02-02", "expurgo": "Interrupcao em situacao de emergencia - ISE"},
            {"inicio": "2026-02-03", "expurgo": None},
            # Antes da série: fora da página, fora da conferência.
            {"inicio": "2017-12-31", "expurgo": "texto antigo"},
        ],
    )
    assert unknown_expurgo_values(con, [t]) == [
        ("Interrupcao em situacao de emergencia - ISE", 2),
        (None, 1),
    ]


def test_aggregates_warn_about_unknown_expurgo(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    con = duckdb.connect()
    logger = "risco_energia_ce.product.distributor_inputs"
    known = write_trechos(
        con, tmp_path / "k.parquet", [{"inicio": "2026-01-10", "expurgo": "Não houve Expurgo"}]
    )
    with caplog.at_level(logging.WARNING, logger=logger):
        materialize_aggregates(con, [known], "k")
    assert not caplog.records
    novo = write_trechos(
        con, tmp_path / "n.parquet", [{"inicio": "2026-01-10", "expurgo": "Motivo novo"}]
    )
    with caplog.at_level(logging.WARNING, logger=logger):
        write_aggregates(con, [novo], tmp_path / "h.parquet", tmp_path / "d.parquet")
        materialize_aggregates(con, [novo], "n")
    messages = [r.getMessage() for r in caplog.records]
    assert len(messages) == 2
    assert all("Motivo novo" in m and "n.parquet" in m for m in messages)


def test_near_duplicates_count_once(tmp_path: Path) -> None:
    con = duckdb.connect()
    t = write_trechos(
        con,
        tmp_path / "t.parquet",
        [
            {"inicio": "2025-01-10 08:15", "afetados": 100, "duracao_min": 60.0},
            {"inicio": "2025-01-10 08:15", "afetados": 100, "duracao_min": 60.0},
            {"inicio": "2025-01-10 09:00", "afetados": 50, "duracao_min": 30.0},
        ],
    )
    total = con.execute(
        f"SELECT sum(afetados) FROM ({hours_sql(unique_trechos_union_sql(con, [t]))})"
    ).fetchall()[0][0]
    assert total == 150


def test_hours_aggregate_sums_customer_hours_by_hour(tmp_path: Path) -> None:
    con = duckdb.connect()
    t = write_trechos(
        con,
        tmp_path / "t.parquet",
        [
            {"inicio": "2025-01-10 08:15", "afetados": 100, "duracao_min": 60.0},
            {"inicio": "2025-01-10 08:40", "afetados": 20, "duracao_min": 30.0},
        ],
    )
    rows = con.execute(
        f"SELECT * FROM ({hours_sql(unique_trechos_union_sql(con, [t]))})"
    ).fetchall()
    assert rows == [(datetime(2025, 1, 10, 8), "nao_programada", "sem_expurgo", 120, 110.0, 2)]


def test_durations_use_the_ceiling_minute(tmp_path: Path) -> None:
    con = duckdb.connect()
    t = write_trechos(
        con,
        tmp_path / "t.parquet",
        [
            {"inicio": "2025-01-10 08:00", "duracao_min": 240.0},
            {"inicio": "2025-01-11 08:00", "duracao_min": 240.5},
            {"inicio": "2025-01-12 08:00", "duracao_min": 10.2},
            {"inicio": "2025-01-13 08:00", "duracao_min": 500.0, "classe": "programada"},
        ],
    )
    rows = con.execute(
        f"SELECT duracao_teto_min, afetados FROM "
        f"({durations_sql(unique_trechos_union_sql(con, [t]))}) ORDER BY 1"
    ).fetchall()
    assert rows == [(11, 1), (240, 1), (241, 1)]


def test_union_reads_history_and_recent(tmp_path: Path) -> None:
    con = duckdb.connect()
    old = write_trechos(con, tmp_path / "h.parquet", [{"inicio": "2024-05-01", "afetados": 7}])
    new = write_trechos(con, tmp_path / "r.parquet", [{"inicio": "2025-05-01", "afetados": 3}])
    total = con.execute(
        f"SELECT sum(afetados) FROM ({unique_trechos_union_sql(con, [old, new])})"
    ).fetchall()[0][0]
    assert total == 10


def test_series_starts_in_2018(tmp_path: Path) -> None:
    con = duckdb.connect()
    t = write_trechos(
        con, tmp_path / "t.parquet", [{"inicio": "2017-12-31 23:00"}, {"inicio": "2018-01-01"}]
    )
    n = con.execute(f"SELECT count(*) FROM ({unique_trechos_union_sql(con, [t])})").fetchall()
    assert n[0][0] == 1


def test_window_from_ficha_and_where() -> None:
    w = window_from_ficha(
        {"inicio": "2026-01-01", "fim_exclusivo": "2026-11-01", "meses_fora": ["2026-09-01"]}
    )
    assert w == Window(date(2026, 1, 1), date(2026, 11, 1), (date(2026, 9, 1),))
    where = w.where("hora")
    for text in ("DATE '2026-01-01'", "DATE '2026-11-01'", "DATE '2026-09-01'"):
        assert text in where


def test_materialize_creates_temp_tables(tmp_path: Path) -> None:
    con = duckdb.connect()
    t = write_trechos(
        con,
        tmp_path / "t.parquet",
        [{"inicio": "2025-01-10 08:15", "afetados": 4}, {"inicio": "2025-02-01", "expurgo": "6"}],
    )
    hours_out, durations_out = tmp_path / "h.parquet", tmp_path / "d.parquet"
    written = write_aggregates(con, [t], hours_out, durations_out)
    assert written == {"horas": 2, "duracoes": 2}
    hours, durations = materialize_aggregates(con, [t], "x")
    for table, path in ((hours, hours_out), (durations, durations_out)):
        diff = con.execute(
            f"SELECT count(*) FROM (SELECT * FROM {table} EXCEPT ALL "
            f"SELECT * FROM {parquet_relation(path)})"
        ).fetchall()[0][0]
        assert diff == 0


@pytest.mark.parametrize("column", ["hora", "mes"])
def test_window_without_exclusions_has_no_month_filter(column: str) -> None:
    assert "NOT IN" not in Window(date(2026, 1, 1), date(2026, 2, 1)).where(column)
