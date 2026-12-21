from datetime import date
from pathlib import Path

import duckdb
import pytest

from risco_energia_ce.errors import DataSchemaError
from risco_energia_ce.product.distributor_quality import (
    missing_since,
    network_counts,
    quality_record,
)
from risco_energia_ce.profiling.columns import quote_literal
from tests.unit.product.trechos_fixture import write_trechos


def _geo(con: duckdb.DuckDBPyConnection, path: Path, circuits: list[str]) -> Path:
    values = ", ".join(f"({quote_literal(c)}, 10)" for c in circuits)
    con.execute(
        f"COPY (SELECT * FROM (VALUES {values}) v(CTMT, uc_total)) "
        f"TO {quote_literal(path.as_posix())} (FORMAT parquet)"
    )
    return path


def test_network_counts_use_the_circuits_with_network(tmp_path: Path) -> None:
    con = duckdb.connect()
    t = write_trechos(
        con,
        tmp_path / "t.parquet",
        [
            {"inicio": "2025-03-01 08:00"},
            {"inicio": "2025-03-01 08:00"},
            {"inicio": "2025-03-01 08:00", "alimentador": "Z"},
        ],
    )
    geo = _geo(con, tmp_path / "g.parquet", ["A"])
    assert network_counts(con, [t], geo)["2025"] == {
        "lidos": 3,
        "quase_duplicados": 1,
        "sem_circuito_unico": 1,
        "mantidos": 1,
    }


def test_network_counts_join_the_years_of_each_file(tmp_path: Path) -> None:
    con = duckdb.connect()
    old = write_trechos(con, tmp_path / "h.parquet", [{"inicio": "2024-05-01 08:00"}])
    new = write_trechos(con, tmp_path / "r.parquet", [{"inicio": "2025-05-01 08:00"}])
    geo = _geo(con, tmp_path / "g.parquet", ["A"])
    counts = network_counts(con, [old, new], geo)
    assert list(counts) == ["2024", "2025"]
    with pytest.raises(DataSchemaError, match="2025"):
        network_counts(con, [new, new], geo)


def _year_2026(con: duckdb.DuckDBPyConnection, path: Path) -> Path:
    rows: list[dict[str, object]] = [
        {"inicio": f"2026-{m:02d}-05 08:00", "municipio_ibge": "2304400"} for m in range(1, 11)
    ]
    rows.append({"inicio": "2026-10-20 08:00", "municipio_ibge": "2307650", "id_origem": "1"})
    rows[8]["municipio_ibge"] = "2307650"
    rows[9]["municipio_ibge"] = "2307650"
    rows[2]["causa_grupo"] = "alivio de carga"
    return write_trechos(con, path, rows)


COUNTS = {"2026": {"lidos": 11, "quase_duplicados": 0, "sem_circuito_unico": 0, "mantidos": 11}}


def test_quality_record(tmp_path: Path) -> None:
    con = duckdb.connect()
    t = _year_2026(con, tmp_path / "t.parquet")
    q = quality_record(con, [t], COUNTS, "23", date(2026, 12, 14), 2018)
    assert q["por_ano"] == [
        {"ano": 2026, **COUNTS["2026"], "causas_sem_grupo": 1, "codigos_repetidos": 1}
    ]
    assert q["acerto_municipio"] == {"ano": 2026, "acertos": 8, "total": 11}
    assert q["publicacao"] == {
        "retrato": "2026-12-14",
        "ultimo_mes_publicado": "2026-10",
        "atraso_dias": 44,
    }


def test_quality_record_without_snapshot(tmp_path: Path) -> None:
    con = duckdb.connect()
    t = _year_2026(con, tmp_path / "t.parquet")
    q = quality_record(con, [t], COUNTS, "23", None, 2018)
    assert q["publicacao"] == {
        "retrato": None,
        "ultimo_mes_publicado": "2026-10",
        "atraso_dias": None,
    }


def test_quality_record_skips_years_before_the_series(tmp_path: Path) -> None:
    con = duckdb.connect()
    t = write_trechos(
        con,
        tmp_path / "t.parquet",
        [{"inicio": "2017-06-01 08:00"}, {"inicio": "2018-06-01 08:00"}],
    )
    counts = {
        y: {"lidos": 1, "quase_duplicados": 0, "sem_circuito_unico": 0, "mantidos": 1}
        for y in ("2017", "2018")
    }
    q = quality_record(con, [t], counts, "23", None, 2018)
    assert [row["ano"] for row in q["por_ano"]] == [2018]
    assert q["acerto_municipio"] is None


def test_missing_since_merges_files(tmp_path: Path) -> None:
    con = duckdb.connect()
    a = write_trechos(
        con,
        tmp_path / "a.parquet",
        [{"inicio": f"2024-{m:02d}-10 08:00"} for m in range(1, 13) if m != 6],
    )
    b = write_trechos(
        con, tmp_path / "b.parquet", [{"inicio": f"2025-{m:02d}-10 08:00"} for m in range(1, 13)]
    )
    assert missing_since(con, [a, b], date(2024, 1, 1), date(2026, 1, 1)) == [date(2024, 6, 1)]
