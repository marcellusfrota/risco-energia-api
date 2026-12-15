"""Chave do alimentador quando o código só é único junto com a subestação (Elektro até 2025)."""

import duckdb

from risco_energia_ce.normalization.feeder_keys import (
    FEEDER_ONLY,
    SUBSTATION_FEEDER,
    schema_with_feeder_key,
)
from risco_energia_ce.normalization.schema_map import schema_for


def keys(rows: list[tuple[str, str | None]]) -> list[object]:
    sql = schema_with_feeder_key(schema_for(2025), SUBSTATION_FEEDER).feeder_sql
    con = duckdb.connect()
    con.execute(
        'CREATE TABLE t ("DscSubestacaoDistribuicao" VARCHAR, "DscAlimentadorSubestacao" VARCHAR)'
    )
    con.executemany("INSERT INTO t VALUES (?, ?)", rows)
    return [r[0] for r in con.execute(f"SELECT {sql} FROM t ORDER BY rowid").fetchall()]


def test_substation_and_number_follow_the_2026_code() -> None:
    assert keys([("IGU02", "22"), ("JAR01", "5"), (" BJP01 ", "005")]) == [
        "IGU02_AL022",
        "JAR01_AL005",
        "BJP01_AL005",
    ]


def test_swapped_columns_are_put_back() -> None:
    # Em 2024, 29.218 linhas da Elektro vieram com a subestação na coluna do alimentador.
    assert keys([("05", "GUP01")]) == ["GUP01_AL005"]


def test_other_shapes_keep_both_parts() -> None:
    assert keys([("MOG I", "A1"), ("IGU02", None)]) == ["MOG I_A1", None]


def test_feeder_only_and_the_2026_layout_are_unchanged() -> None:
    assert schema_with_feeder_key(schema_for(2025), FEEDER_ONLY) == schema_for(2025)
    assert schema_with_feeder_key(schema_for(2026), SUBSTATION_FEEDER) == schema_for(2026)
