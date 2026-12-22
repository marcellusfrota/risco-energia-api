"""Entradas do painel de um estado novo (desenho da Fase 2 §6).

O painel do Ceará (`modeling/panel.py`) lê trechos cujo alimentador já é o `COD_ID` da BDGD.
Em SP, o código sai da auditoria da junção: só entram os trechos com circuito único
(`match` ou `match_sem_geometria`), com o `COD_ID` no lugar do código do arquivo. Antes, os
quase-duplicados saem (D-046): um trecho igual a outro em todas as colunas de conteúdo fica
uma vez só, o primeiro pelo `trecho_id`.
"""

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import duckdb

from risco_energia_ce.errors import DataSchemaError
from risco_energia_ce.matching.feeder_join import UNAMBIGUOUS
from risco_energia_ce.profiling.columns import (
    describe,
    parquet_relation,
    quote_ident,
    quote_literal,
)

# Colunas que mudam entre cópias do mesmo trecho e ficam fora da comparação (D-046).
NEAR_DUPLICATE_IGNORED = ("trecho_id", "id_origem", "evento_id", "ocorrencia", "evento_ise")


def unique_trechos_sql(
    con: duckdb.DuckDBPyConnection, trechos: Path, year: int | None = None
) -> str:
    """Trechos sem os quase-duplicados (D-046): o primeiro `trecho_id` de cada grupo igual.

    Com `year`, só os trechos desse ano. Filtrar antes dá o mesmo que filtrar depois: `ano` é
    coluna de conteúdo (fora de `NEAR_DUPLICATE_IGNORED`), então um grupo de quase-duplicados
    nunca atravessa dois anos. Filtrar antes só deixa a janela menor.
    """
    t = parquet_relation(trechos)
    content = [name for name, _ in describe(con, t) if name not in NEAR_DUPLICATE_IGNORED]
    key = ", ".join(quote_ident(c) for c in content)
    where = "" if year is None else f" WHERE ano = {int(year)}"
    return (
        f"SELECT * FROM {t}{where} "
        f"QUALIFY row_number() OVER (PARTITION BY {key} ORDER BY trecho_id) = 1"
    )


def model_trechos_sql(con: duckdb.DuckDBPyConnection, trechos: Path, join_audit: Path) -> str:
    """Trechos únicos com circuito único, com o `COD_ID` da BDGD como alimentador.

    Levam duração, causa e município porque a ficha do produto usa a mesma base (D-054).
    """
    statuses = ", ".join(quote_literal(s) for s in UNAMBIGUOUS)
    return f"""
    SELECT j.ctmt_cod_id AS alimentador, u.trecho_id, u.inicio, u.classe, u.afetados,
           u.duracao_min, u.causa_grupo, u.municipio_ibge
    FROM ({unique_trechos_sql(con, trechos)}) u
    JOIN {parquet_relation(join_audit)} j USING (trecho_id)
    WHERE j.status IN ({statuses})
    ORDER BY alimentador, inicio, trecho_id
    """


def _single(con: duckdb.DuckDBPyConnection, sql: str) -> int:
    row = con.execute(sql).fetchone()
    return int(row[0]) if row else 0


def count_by_year(con: duckdb.DuckDBPyConnection, relation: str) -> dict[str, int]:
    """Linhas por ano de início (`sem_inicio` para início nulo)."""
    rows = con.execute(
        "SELECT coalesce(CAST(year(inicio) AS VARCHAR), 'sem_inicio'), count(*) "
        f"FROM {relation} GROUP BY 1"
    ).fetchall()
    return {str(y): int(n) for y, n in rows}


def year_counts(
    read: Mapping[str, int], unique: Mapping[str, int], kept: Mapping[str, int]
) -> dict[str, dict[str, int]]:
    """Por ano lido: lidos = quase-duplicados + sem circuito único + mantidos."""
    return {
        y: {
            "lidos": read[y],
            "quase_duplicados": read[y] - unique.get(y, 0),
            "sem_circuito_unico": unique.get(y, 0) - kept.get(y, 0),
            "mantidos": kept.get(y, 0),
        }
        for y in sorted(read)
    }


def audited_counts(
    con: duckdb.DuckDBPyConnection, trechos: Path, join_audit: Path
) -> dict[str, dict[str, int]]:
    """As contagens de `write_model_inputs` por ano, sem gravar os trechos do modelo."""
    return year_counts(
        count_by_year(con, parquet_relation(trechos)),
        count_by_year(con, f"({unique_trechos_sql(con, trechos)})"),
        count_by_year(con, f"({model_trechos_sql(con, trechos, join_audit)})"),
    )


def write_model_inputs(
    con: duckdb.DuckDBPyConnection,
    trechos: Path,
    join_audit: Path,
    shapes: Path,
    consumers: Path,
    trechos_out: Path,
    geo_out: Path,
) -> dict[str, Any]:
    """Grava os trechos do modelo e a rede de cada circuito; devolve as contagens.

    Por ano de início: lidos = quase-duplicados + sem circuito único + mantidos.
    """
    audit = parquet_relation(join_audit)
    repeated = _single(con, f"SELECT count(*) - count(DISTINCT trecho_id) FROM {audit}")
    if repeated:
        raise DataSchemaError(f"{join_audit.name}: {repeated} trecho_id repetidos na junção.")
    shapes_rel, uc_rel = parquet_relation(shapes), parquet_relation(consumers)
    for rel, name in ((shapes_rel, shapes.name), (uc_rel, consumers.name)):
        dup = _single(con, f"SELECT count(*) - count(DISTINCT CTMT) FROM {rel}")
        if dup:
            raise DataSchemaError(f"{name}: {dup} circuitos repetidos.")
    trechos_out.parent.mkdir(parents=True, exist_ok=True)
    geo_out.parent.mkdir(parents=True, exist_ok=True)
    con.execute(
        f"COPY ({model_trechos_sql(con, trechos, join_audit)}) "
        f"TO {quote_literal(trechos_out.as_posix())} (FORMAT parquet)"
    )
    con.execute(
        f"""COPY (SELECT f.CTMT, f.comprimento_km, f.envoltoria_km2, u.uc_total
                  FROM {shapes_rel} f LEFT JOIN {uc_rel} u USING (CTMT) ORDER BY f.CTMT)
            TO {quote_literal(geo_out.as_posix())} (FORMAT parquet)"""
    )
    per_year = year_counts(
        count_by_year(con, parquet_relation(trechos)),
        count_by_year(con, f"({unique_trechos_sql(con, trechos)})"),
        count_by_year(con, parquet_relation(trechos_out)),
    )
    total = {k: sum(v[k] for v in per_year.values()) for k in next(iter(per_year.values()))}
    return {
        "trechos": {
            "por_ano": per_year,
            "total": total,
            # Parcela dos trechos únicos que chega a um circuito: o histórico de cada ano.
            "parcela_mantida": {
                y: v["mantidos"] / (v["lidos"] - v["quase_duplicados"])
                for y, v in per_year.items()
                if v["lidos"] > v["quase_duplicados"]
            },
        },
        "circuitos_com_forma": _single(con, f"SELECT count(*) FROM {shapes_rel}"),
        "circuitos_com_uc": _single(con, f"SELECT count(*) FROM {uc_rel}"),
    }
