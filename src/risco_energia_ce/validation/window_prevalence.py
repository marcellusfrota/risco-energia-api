"""Prevalência do rótulo por janela (Fase 2, desenho §5, etapa 2), sem modelo.

A chance do produto é a de ao menos um dia relevante na semana ISO ou no mês civil. Um dia
é relevante quando a soma de afetados dos trechos não programados iniciados nele chega a
`k` (a mesma regra do painel do Ceará). Aqui se mede quantos pares circuito-janela foram
positivos.

Universo: alimentadores com algum registro (de qualquer classe) no período. Ele não depende
da BDGD, então serve antes da etapa de rede e vale igual para o Ceará na comparação. A chave
do circuito leva a distribuidora, porque códigos podem se repetir entre elas.
"""

from collections.abc import Mapping
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import duckdb

from risco_energia_ce.modeling.panel import K_PRIMARY
from risco_energia_ce.normalization.trechos import CLASS_UNPLANNED
from risco_energia_ce.profiling.columns import parquet_relation, quote_literal

HORIZONS = ("dia", "semana", "mes")
# Proposta (não vem do SPECS): circuito "quase sempre" positivo em 90% ou mais das janelas.
ALMOST_ALWAYS = 0.9


def window_bounds(start: date, end: date, horizon: str) -> list[tuple[date, date]]:
    """Janelas inteiras dentro de [start, end), como pares [início, fim)."""
    if horizon == "dia":
        return [
            (start + timedelta(days=i), start + timedelta(days=i + 1))
            for i in range((end - start).days)
        ]
    if horizon == "semana":
        first = start + timedelta(days=(7 - start.weekday()) % 7)
        weeks = []
        while first + timedelta(days=7) <= end:
            weeks.append((first, first + timedelta(days=7)))
            first += timedelta(days=7)
        return weeks
    if horizon == "mes":
        month = start if start.day == 1 else _next_month(start)
        months = []
        while _next_month(month) <= end:
            months.append((month, _next_month(month)))
            month = _next_month(month)
        return months
    raise ValueError(f"Horizonte desconhecido: {horizon!r}")


def _next_month(day: date) -> date:
    return date(day.year + day.month // 12, day.month % 12 + 1, 1)


def _units_sql(sources: Mapping[str, Path], start: date, end: date, k: int) -> tuple[str, str]:
    """SQL do universo de circuitos e dos dias relevantes, com a chave `fonte:alimentador`."""
    universe, relevant = [], []
    period = f"inicio >= DATE '{start}' AND inicio < DATE '{end}'"
    for key, path in sorted(sources.items()):
        t, prefix = parquet_relation(path), quote_literal(f"{key}:")
        universe.append(
            f"SELECT DISTINCT {prefix} || alimentador AS unidade FROM {t} "
            f"WHERE alimentador IS NOT NULL AND {period}"
        )
        relevant.append(
            f"SELECT {prefix} || alimentador AS unidade, CAST(inicio AS DATE) AS dia FROM {t} "
            f"WHERE alimentador IS NOT NULL AND classe = '{CLASS_UNPLANNED}' AND {period} "
            f"GROUP BY 1, 2 HAVING sum(afetados) >= {int(k)}"
        )
    return " UNION ".join(universe), " UNION ALL ".join(relevant)


def window_prevalence(
    con: duckdb.DuckDBPyConnection,
    sources: Mapping[str, Path],
    start: date,
    end: date,
    k: int = K_PRIMARY,
) -> dict[str, Any]:
    """Pares circuito-janela positivos por horizonte, e a distribuição por circuito."""
    universe, relevant = _units_sql(sources, start, end, k)
    con.execute(f"CREATE OR REPLACE TEMP TABLE wp_units AS {universe}")
    con.execute(f"CREATE OR REPLACE TEMP TABLE wp_days AS {relevant}")
    row = con.execute("SELECT count(*) FROM wp_units").fetchone()
    n_units = int(row[0]) if row else 0
    result: dict[str, Any] = {
        "k": k,
        "inicio": start.isoformat(),
        "fim": end.isoformat(),
        "circuitos": n_units,
        "janelas": {},
    }
    for horizon in HORIZONS:
        bounds = window_bounds(start, end, horizon)
        if not bounds:
            raise ValueError(f"Nenhuma janela inteira de {horizon} entre {start} e {end}.")
        values = ", ".join(f"(DATE '{w0}', DATE '{w1}')" for w0, w1 in bounds)
        stats = con.execute(
            f"""
            WITH windows AS (SELECT * FROM (VALUES {values}) w(w0, w1)),
            pos AS (
                SELECT DISTINCT d.unidade, w.w0 FROM wp_days d
                JOIN windows w ON d.dia >= w.w0 AND d.dia < w.w1),
            per AS (
                SELECT u.unidade, count(p.w0) AS n FROM wp_units u
                LEFT JOIN pos p USING (unidade) GROUP BY 1)
            SELECT coalesce(sum(n), 0),
                   quantile_cont(n / {len(bounds)}, [0.1, 0.25, 0.5, 0.75, 0.9]),
                   count(*) FILTER (WHERE n >= {ALMOST_ALWAYS} * {len(bounds)}),
                   count(*) FILTER (WHERE n = 0)
            FROM per
            """
        ).fetchone()
        positives = int(stats[0]) if stats else 0
        pairs = n_units * len(bounds)
        result["janelas"][horizon] = {
            "janelas": len(bounds),
            "circuito_janelas": pairs,
            "positivas": positives,
            "prevalencia": positives / pairs if pairs else None,
            "taxa_por_circuito": [float(x) for x in stats[1]] if stats and stats[1] else [],
            "circuitos_quase_sempre": int(stats[2]) if stats else 0,
            "circuitos_nunca": int(stats[3]) if stats else 0,
        }
    return result
