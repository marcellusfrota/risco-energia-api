"""Conferência de um arquivo anual de interrupções antes do uso.

Em 2026-12-14 o catálogo da ANEEL serviu, por menos de uma hora, um arquivo de 2026 vazio e
com o leiaute de 2025. Um arquivo só é aceito com linhas e com todas as colunas que o
esquema do ano lê.
"""

import re
from dataclasses import dataclass, fields
from pathlib import Path

import duckdb

from risco_energia_ce.normalization.schema_map import InterruptionSchema, schema_for
from risco_energia_ce.profiling.columns import describe, parquet_relation

_QUOTED = re.compile(r'"([^"]+)"')


def required_columns(schema: InterruptionSchema) -> set[str]:
    """Colunas citadas entre aspas nas expressões SQL do esquema."""
    found: set[str] = set()
    for item in fields(schema):
        value = getattr(schema, item.name)
        if isinstance(value, str):
            found.update(_QUOTED.findall(value))
    return found


@dataclass(frozen=True)
class SnapshotCheck:
    year: int
    rows: int
    missing_columns: tuple[str, ...]

    @property
    def usable(self) -> bool:
        return self.rows > 0 and not self.missing_columns


def check_annual_file(con: duckdb.DuckDBPyConnection, path: Path, year: int) -> SnapshotCheck:
    relation = parquet_relation(path)
    columns = {name for name, _ in describe(con, relation)}
    row = con.execute(f"SELECT count(*) FROM {relation}").fetchone()
    missing = tuple(sorted(required_columns(schema_for(year)) - columns))
    return SnapshotCheck(year=year, rows=int(row[0]) if row else 0, missing_columns=missing)
