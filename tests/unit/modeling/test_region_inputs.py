"""Trechos do modelo de SP: quase-duplicados (D-046), circuito único e contagens que somam."""

from pathlib import Path

import duckdb
import pandas as pd
import pyarrow.parquet as pq
import pytest

from risco_energia_ce.errors import DataSchemaError
from risco_energia_ce.modeling.region_inputs import (
    audited_counts,
    unique_trechos_sql,
    write_model_inputs,
    year_counts,
)
from risco_energia_ce.profiling.columns import quote_literal

TRECHOS = """SELECT * FROM (VALUES
    ('t1', 'e1', 'o1', NULL, NULL, 'AL1', TIMESTAMP '2026-01-05 10:00', 'nao_programada', 150, 60.0, 'Vento', '3550308'),
    ('t2', 'e2', 'o2', 'x', 'y', 'AL1', TIMESTAMP '2026-01-05 10:00', 'nao_programada', 150, 60.0, 'Vento', '3550308'),
    ('t3', 'e3', 'o3', NULL, NULL, 'AL1', TIMESTAMP '2026-01-05 10:00', 'nao_programada', 151, 60.0, 'Vento', '3550308'),
    ('t4', 'e4', 'o4', NULL, NULL, 'AL9', TIMESTAMP '2025-03-01 08:00', 'nao_programada', 50, 30.0, 'Árvore', '3550308'),
    ('t5', 'e5', 'o5', NULL, NULL, 'AL7', TIMESTAMP '2025-03-02 08:00', 'programada', 10, 90.0, 'Manutenção', NULL)
) v(trecho_id, evento_id, id_origem, ocorrencia, evento_ise, alimentador, inicio, classe,
    afetados, duracao_min, causa_grupo, municipio_ibge)"""
AUDIT = """SELECT * FROM (VALUES
    ('t1', 'match', 'CA'), ('t2', 'match', 'CA'), ('t3', 'match', 'CA'),
    ('t4', 'ambiguo', NULL), ('t5', 'match_sem_geometria', 'CC')
) v(trecho_id, status, ctmt_cod_id)"""
SHAPES = (
    "SELECT * FROM (VALUES ('CA', 12.5, 3.0), ('CB', 1.0, 0.5)) "
    "v(CTMT, comprimento_km, envoltoria_km2)"
)
CONSUMERS = "SELECT * FROM (VALUES ('CA', 900)) v(CTMT, uc_total)"


def write(con: duckdb.DuckDBPyConnection, sql: str, path: Path) -> Path:
    con.execute(f"COPY ({sql}) TO {quote_literal(path.as_posix())} (FORMAT parquet)")
    return path


def inputs(con: duckdb.DuckDBPyConnection, tmp: Path, audit: str = AUDIT) -> list[Path]:
    return [
        write(con, TRECHOS, tmp / "t.parquet"),
        write(con, audit, tmp / "j.parquet"),
        write(con, SHAPES, tmp / "f.parquet"),
        write(con, CONSUMERS, tmp / "u.parquet"),
        tmp / "tm.parquet",
        tmp / "g.parquet",
    ]


def test_model_trechos_drop_near_duplicates_and_keep_unique_circuits(tmp_path: Path) -> None:
    con = duckdb.connect()
    paths = inputs(con, tmp_path)
    counts = write_model_inputs(con, *paths)
    kept = pd.read_parquet(paths[4])
    # t2 só difere de t1 nas colunas ignoradas (D-046); t4 é ambíguo; t5 tem circuito único.
    assert kept["trecho_id"].tolist() == ["t1", "t3", "t5"]
    assert kept["alimentador"].tolist() == ["CA", "CA", "CC"]
    per_year = counts["trechos"]["por_ano"]
    assert per_year["2026"] == {
        "lidos": 3,
        "quase_duplicados": 1,
        "sem_circuito_unico": 0,
        "mantidos": 2,
    }
    assert per_year["2025"] == {
        "lidos": 2,
        "quase_duplicados": 0,
        "sem_circuito_unico": 1,
        "mantidos": 1,
    }
    assert counts["trechos"]["total"]["lidos"] == 5
    geo = pd.read_parquet(paths[5]).set_index("CTMT")
    assert geo.loc["CA", "uc_total"] == 900 and pd.isna(geo.loc["CB", "uc_total"])


def test_repeated_trecho_in_the_join_audit_is_an_error(tmp_path: Path) -> None:
    con = duckdb.connect()
    repeated = AUDIT.replace("('t3', 'match', 'CA')", "('t1', 'match', 'CA')")
    with pytest.raises(DataSchemaError, match="repetidos"):
        write_model_inputs(con, *inputs(con, tmp_path, repeated))


def test_model_trechos_carry_what_the_sheet_needs(tmp_path: Path) -> None:
    # A ficha do produto usa a mesma base do modelo (D-054 §5.3).
    con = duckdb.connect()
    paths = inputs(con, tmp_path)
    write_model_inputs(con, *paths)
    assert pq.read_schema(paths[4]).names == [
        "alimentador",
        "trecho_id",
        "inicio",
        "classe",
        "afetados",
        "duracao_min",
        "causa_grupo",
        "municipio_ibge",
    ]


def test_year_counts_add_up() -> None:
    r = year_counts({"2025": 10}, {"2025": 8}, {"2025": 6})
    assert r == {
        "2025": {"lidos": 10, "quase_duplicados": 2, "sem_circuito_unico": 2, "mantidos": 6}
    }


def test_year_counts_follow_the_years_read() -> None:
    r = year_counts({"2026": 1, "2024": 3}, {"2024": 3}, {})
    assert list(r) == ["2024", "2026"]
    assert r["2026"] == {"lidos": 1, "quase_duplicados": 1, "sem_circuito_unico": 0, "mantidos": 0}


def test_audited_counts_match_the_model_inputs(tmp_path: Path) -> None:
    # Sem gravar os trechos do modelo, as contagens são as mesmas de write_model_inputs.
    con = duckdb.connect()
    paths = inputs(con, tmp_path)
    counts = write_model_inputs(con, *paths)
    assert audited_counts(con, paths[0], paths[1]) == counts["trechos"]["por_ano"]


YEARS = """SELECT * FROM (VALUES
    ('t1', 2025, TIMESTAMP '2025-02-01 10:00', 10), ('t2', 2025, TIMESTAMP '2025-02-01 10:00', 10),
    ('t3', 2026, TIMESTAMP '2026-02-01 10:00', 20), ('t4', 2026, TIMESTAMP '2026-02-01 10:00', 20),
    ('t5', 2026, TIMESTAMP '2026-03-01 10:00', 30)
) v(trecho_id, ano, inicio, afetados)"""


def test_unique_trechos_of_one_year_are_the_full_rule_filtered(tmp_path: Path) -> None:
    # t1/t2 e t3/t4 são quase-duplicados (só o trecho_id muda); t5 é único
    con = duckdb.connect()
    path = write(con, YEARS, tmp_path / "anos.parquet")
    full_sql = unique_trechos_sql(con, path)
    full = con.execute(f"SELECT trecho_id FROM ({full_sql}) WHERE ano = 2026 ORDER BY 1").fetchall()
    one = con.execute(f"SELECT trecho_id FROM ({unique_trechos_sql(con, path, 2026)}) ORDER BY 1")
    assert one.fetchall() == full == [("t3",), ("t5",)]
