"""Perfil das interrupções de uma distribuidora (Fase 2, desenho §5, etapa 1)."""

import statistics
import unicodedata
from calendar import monthrange
from collections.abc import Mapping, Sequence
from dataclasses import asdict
from datetime import date
from pathlib import Path
from typing import Any

import duckdb

from risco_energia_ce.normalization.distributor import list_agents, resolve_agent_columns
from risco_energia_ce.normalization.trechos import CLASS_UNPLANNED
from risco_energia_ce.product.reliability import CAUSE_LABELS
from risco_energia_ce.profiling.columns import describe, parquet_relation, quote_ident
from risco_energia_ce.profiling.schema_diff import diff_schemas

# Proposta (não vem do SPECS): os meses do fim do ano com menos da metade da mediana mensal
# do ano não contam como publicados (um registro solto no mês seguinte não conta). A mediana
# é a do ano inteiro: um mês inflado no começo (ex.: janeiro de 2026 na CPFL Santa Cruz,
# com quase duplicatas) não pode cortar o resto.
VOLUME_SHARE = 0.5
_BY_YEAR_KEYS = (
    "trechos",
    "sem_alimentador",
    "sem_municipio",
    "sem_causa",
    "afetados_invalido",
    "duracao_invalida",
    "alimentadores",
    "nao_programados",
    "codigo_repetido",
)


def agent_acronyms(con: duckdb.DuckDBPyConnection, extract: Path) -> list[str]:
    """Siglas distintas (sem espaços nas pontas) de um extrato: confirma o CNPJ escolhido."""
    relation = parquet_relation(extract)
    columns = [name for name, _ in describe(con, relation)]
    rows = list_agents(con, relation, resolve_agent_columns(columns))
    return sorted({(r.sigla or "").strip() for r in rows})


def column_fill(con: duckdb.DuckDBPyConnection, extract: Path) -> dict[str, float]:
    """Fração de valores não nulos por coluna (0 a 1), na ordem do arquivo."""
    relation = parquet_relation(extract)
    names = [name for name, _ in describe(con, relation)]
    counts = ", ".join(f"count({quote_ident(c)})" for c in names)
    row = con.execute(f"SELECT count(*), {counts} FROM {relation}").fetchone()
    if row is None or not row[0]:
        return dict.fromkeys(names, 0.0)
    total = int(row[0])
    return {c: int(v) / total for c, v in zip(names, row[1:], strict=True)}


def schema_change(con: duckdb.DuckDBPyConnection, old: Path, new: Path) -> dict[str, Any]:
    """Diff de esquema e preenchimento das colunas entre dois extratos (ex.: 2025 → 2026)."""
    diff = diff_schemas(describe(con, parquet_relation(old)), describe(con, parquet_relation(new)))
    return {
        "esquema": asdict(diff),
        "preenchimento": {"antes": column_fill(con, old), "depois": column_fill(con, new)},
    }


def trechos_by_year(con: duckdb.DuckDBPyConnection, trechos: Path) -> dict[str, dict[str, int]]:
    t = parquet_relation(trechos)
    rows = con.execute(
        f"""
        SELECT ano, count(*),
               count(*) FILTER (WHERE alimentador IS NULL),
               count(*) FILTER (WHERE municipio_ibge IS NULL),
               count(*) FILTER (WHERE causa_grupo IS NULL),
               count(*) FILTER (WHERE afetados IS NULL OR afetados < 0),
               count(*) FILTER (WHERE duracao_min IS NULL OR duracao_min < 0),
               count(DISTINCT alimentador),
               count(*) FILTER (WHERE classe = '{CLASS_UNPLANNED}'),
               -- linhas a mais com o mesmo id de linha (CodInterrupcao) no ano
               count(id_origem) - count(DISTINCT id_origem)
        FROM {t} GROUP BY 1 ORDER BY 1
        """
    ).fetchall()
    return {str(r[0]): dict(zip(_BY_YEAR_KEYS, (int(v) for v in r[1:]), strict=True)) for r in rows}


def feeder_overlap(
    con: duckdb.DuckDBPyConnection, trechos: Path, first: int, second: int
) -> dict[str, int]:
    """Alimentadores com registro nos dois anos: estabilidade dos códigos."""
    row = con.execute(
        f"""
        SELECT count(*) FILTER (WHERE a AND b), count(*) FILTER (WHERE a AND NOT b),
               count(*) FILTER (WHERE b AND NOT a)
        FROM (SELECT alimentador, bool_or(ano = {int(first)}) a, bool_or(ano = {int(second)}) b
              FROM {parquet_relation(trechos)}
              WHERE ano IN ({int(first)}, {int(second)}) AND alimentador IS NOT NULL
              GROUP BY 1)
        """
    ).fetchone()
    both, only_first, only_second = (int(v) for v in row) if row else (0, 0, 0)
    return {"nos_dois": both, "so_primeiro": only_first, "so_segundo": only_second}


def fold(text: str) -> str:
    """Minúsculas e sem acentos: SP grava 'Proprias do sistema'; a ficha usa 'próprias'."""
    decomposed = unicodedata.normalize("NFKD", text.strip().lower())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


_SHEET_GROUPS = frozenset(fold(k) for k in CAUSE_LABELS)


def cause_coverage(
    con: duckdb.DuckDBPyConnection, trechos: Path, years: Sequence[int]
) -> dict[str, Any]:
    """Grupos de causa dos trechos não programados contra os grupos da ficha.

    A comparação ignora maiúsculas e acentos; as grafias encontradas vão em `grafias`.
    """
    listed = ", ".join(str(int(y)) for y in years)
    rows = con.execute(
        f"SELECT causa_grupo, count(*) FROM {parquet_relation(trechos)} "
        f"WHERE classe = '{CLASS_UNPLANNED}' AND ano IN ({listed}) GROUP BY 1 ORDER BY 2 DESC, 1"
    ).fetchall()
    unmapped: dict[str, int] = {}
    for raw, n in rows:
        key = fold(str(raw)) if raw is not None else "(vazio)"
        if key not in _SHEET_GROUPS:
            unmapped[key] = unmapped.get(key, 0) + int(n)
    total = sum(int(n) for _, n in rows)
    return {
        "anos": list(years),
        "trechos": total,
        "com_grupo_da_ficha": total - sum(unmapped.values()),
        "sem_grupo": dict(sorted(unmapped.items())),
        "grafias": {str(raw) if raw is not None else "(vazio)": int(n) for raw, n in rows},
    }


def near_duplicates(con: duckdb.DuckDBPyConnection, trechos: Path) -> dict[str, dict[str, int]]:
    """Trechos repetidos com outro código: mesmo alimentador, início, fim e afetados.

    A remoção de duplicatas exatas (D-003) não pega esses casos, porque o código do trecho
    muda. Só entram os meses com excesso.
    """
    rows = con.execute(
        f"""
        SELECT strftime(inicio, '%Y-%m') AS mes, count(*) AS n,
               count(DISTINCT (alimentador, inicio, fim, afetados)) AS distintos
        FROM {parquet_relation(trechos)} WHERE inicio IS NOT NULL
        GROUP BY 1 HAVING count(*) > count(DISTINCT (alimentador, inicio, fim, afetados))
        ORDER BY 1
        """
    ).fetchall()
    return {
        str(m): {"trechos": int(n), "distintos": int(d), "excesso": int(n) - int(d)}
        for m, n, d in rows
    }


def last_month_with_volume(monthly: Mapping[int, int], share: float = VOLUME_SHARE) -> int | None:
    """Último mês publicado: corta do fim os meses com menos de `share` da mediana do ano."""
    if not monthly:
        return None
    floor = share * statistics.median(monthly.values())
    months = sorted(monthly)
    while months and monthly[months[-1]] < floor:
        months.pop()
    return months[-1] if months else None


def publication_lag(
    con: duckdb.DuckDBPyConnection, trechos: Path, year: int, snapshot: date
) -> dict[str, Any]:
    """Último mês publicado no retrato do arquivo do ano e o atraso até a data do retrato."""
    t = parquet_relation(trechos)
    rows = con.execute(
        f"SELECT month(inicio), count(*) FROM {t} WHERE ano = {int(year)} GROUP BY 1 ORDER BY 1"
    ).fetchall()
    monthly = {int(m): int(n) for m, n in rows}
    last_start = con.execute(f"SELECT max(inicio) FROM {t} WHERE ano = {int(year)}").fetchone()
    month = last_month_with_volume(monthly)
    end = date(year, month, monthrange(year, month)[1]) if month else None
    return {
        "retrato": snapshot.isoformat(),
        "ultimo_inicio": str(last_start[0]) if last_start else None,
        "trechos_por_mes": {str(m): n for m, n in monthly.items()},
        "ultimo_mes_com_volume": month,
        "atraso_dias": (snapshot - end).days if end else None,
    }
