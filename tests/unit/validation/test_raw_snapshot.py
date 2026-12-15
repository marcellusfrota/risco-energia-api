"""Conferência de arquivo anual: vazio ou com leiaute de outro ano é recusado."""

from pathlib import Path

import duckdb

from risco_energia_ce.normalization.schema_map import schema_for
from risco_energia_ce.profiling.columns import quote_ident, quote_literal
from risco_energia_ce.validation.raw_snapshot import check_annual_file, required_columns


def _write(path: Path, columns: set[str], rows: int) -> None:
    select = ", ".join(f"'x' AS {quote_ident(c)}" for c in sorted(columns))
    where = "" if rows else " WHERE false"
    duckdb.connect().execute(
        f"COPY (SELECT {select}{where}) TO {quote_literal(path.as_posix())} (FORMAT parquet)"
    )


def test_required_columns_differ_between_layouts() -> None:
    assert "CodInterrupcao" in required_columns(schema_for(2026))
    assert "CodInterrupcao" not in required_columns(schema_for(2025))


def test_check_annual_file_accepts_full_layout_and_rejects_empty_or_old(tmp_path: Path) -> None:
    con = duckdb.connect()
    good = tmp_path / "good.parquet"
    empty = tmp_path / "empty.parquet"
    old = tmp_path / "old.parquet"
    _write(good, required_columns(schema_for(2026)), rows=1)
    _write(empty, required_columns(schema_for(2026)), rows=0)
    _write(old, required_columns(schema_for(2025)), rows=1)

    assert check_annual_file(con, good, 2026).usable
    assert check_annual_file(con, empty, 2026).rows == 0
    assert not check_annual_file(con, empty, 2026).usable
    checked = check_annual_file(con, old, 2026)
    assert not checked.usable
    assert "CodInterrupcao" in checked.missing_columns
