"""Trechos sintéticos no formato normalizado, para os testes da página da distribuidora."""

from collections.abc import Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd

from risco_energia_ce.profiling.columns import quote_literal

TRECHO_DEFAULTS: dict[str, Any] = {
    "evento_id": None,
    "ocorrencia": None,
    "evento_ise": None,
    "alimentador": "A",
    "municipio_ibge": None,
    "classe": "nao_programada",
    "afetados": 1,
    "duracao_min": 1.0,
    "causa_grupo": "Meio ambiente",
    "expurgo": "0",
}

COLUMNS = (
    "trecho_id",
    "evento_id",
    "id_origem",
    "ocorrencia",
    "evento_ise",
    "ano",
    "alimentador",
    "municipio_ibge",
    "inicio",
    "classe",
    "afetados",
    "duracao_min",
    "causa_grupo",
    "expurgo",
)

_TYPES = {
    "trecho_id": "BIGINT",
    "evento_id": "VARCHAR",
    "id_origem": "VARCHAR",
    "ocorrencia": "VARCHAR",
    "evento_ise": "VARCHAR",
    "ano": "INTEGER",
    "alimentador": "VARCHAR",
    "municipio_ibge": "VARCHAR",
    "inicio": "TIMESTAMP",
    "classe": "VARCHAR",
    "afetados": "BIGINT",
    "duracao_min": "DOUBLE",
    "causa_grupo": "VARCHAR",
    "expurgo": "VARCHAR",
}


def write_trechos(
    con: duckdb.DuckDBPyConnection, path: Path, rows: Sequence[Mapping[str, Any]]
) -> Path:
    """Grava `rows` com os padrões de `TRECHO_DEFAULTS`; `inicio` é obrigatório.

    `trecho_id` é sequencial, `id_origem` repete o `trecho_id` e `ano` sai de `inicio`,
    salvo quando a linha traz o valor.
    """
    records = []
    for i, row in enumerate(rows, start=1):
        start = pd.Timestamp(row["inicio"]).to_pydatetime()
        assert isinstance(start, datetime)
        record = {**TRECHO_DEFAULTS, "trecho_id": i, "id_origem": str(i), "ano": start.year}
        record.update(row)
        record["inicio"] = start
        records.append({c: record[c] for c in COLUMNS})
    frame = pd.DataFrame.from_records(records, columns=list(COLUMNS))
    con.register("_trechos_fixture", frame)
    casts = ", ".join(f'CAST("{c}" AS {t}) AS "{c}"' for c, t in _TYPES.items())
    con.execute(
        f"COPY (SELECT {casts} FROM _trechos_fixture) "
        f"TO {quote_literal(path.as_posix())} (FORMAT parquet)"
    )
    con.unregister("_trechos_fixture")
    return path
