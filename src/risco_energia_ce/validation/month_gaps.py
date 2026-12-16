"""Meses sem dado de uma distribuidora (desenho da Fase 2 §6; D-051).

Um mês inteiro sem trechos, entre meses publicados, é falha de envio ou de publicação, e não
um mês sem interrupções: contá-lo como negativo inventaria dias sem interrupção. Medido em
2026-12-15: a CPFL Piratininga não tem nenhum trecho em jun/2022, out/2024 e set/2026; nas
outras seis distribuidoras, o mês mais fraco de 2018 a out/2026 tem 44,2% da mediana do ano
(CPFL Santa Cruz, mai/2018).
"""

import statistics
from collections.abc import Mapping
from datetime import date
from pathlib import Path
from typing import Any

import duckdb

from risco_energia_ce.profiling.columns import parquet_relation
from risco_energia_ce.validation.interruption_profile import last_month_with_volume

# Fração da mediana do ano abaixo da qual o mês conta como sem dado. Fica longe dos meses
# reais mais fracos (44%) e pega os meses vazios (0%).
GAP_SHARE = 0.10


def read_period(panel_start: date, panel_end: date) -> tuple[date, date]:
    """Do início do painel ao fim do ano do último dia: a D-047 precisa do ano inteiro para
    achar o último mês publicado."""
    return panel_start, date(panel_end.year + 1, 1, 1)


def monthly_counts(
    con: duckdb.DuckDBPyConnection, trechos: Path, start: date, end: date
) -> dict[date, int]:
    """Trechos por mês de início (todas as classes), de `start` até antes de `end`."""
    rows = con.execute(
        f"""SELECT CAST(date_trunc('month', inicio) AS DATE), count(*)
            FROM {parquet_relation(trechos)}
            WHERE inicio >= DATE '{start}' AND inicio < DATE '{end}'
            GROUP BY 1 ORDER BY 1"""
    ).fetchall()
    return {m: int(n) for m, n in rows}


def month_shares(monthly: Mapping[date, int]) -> dict[date, float]:
    """Parcela de cada mês publicado na mediana mensal do seu ano (mês ausente vale zero).

    Em cada ano, o período publicado vai de janeiro ao último mês com volume (D-047).
    """
    by_year: dict[int, dict[int, int]] = {}
    for month, n in monthly.items():
        by_year.setdefault(month.year, {})[month.month] = n
    shares: dict[date, float] = {}
    for year in sorted(by_year):
        last = last_month_with_volume(by_year[year])
        if last is None:
            continue
        full = {m: by_year[year].get(m, 0) for m in range(1, last + 1)}
        median = statistics.median(full.values())
        for m, n in full.items():
            shares[date(year, m, 1)] = n / median if median else 0.0
    return shares


def missing_months(monthly: Mapping[date, int], share: float = GAP_SHARE) -> list[date]:
    """Meses publicados com menos de `share` da mediana do ano."""
    return sorted(m for m, s in month_shares(monthly).items() if s < share)


def gap_summary(monthly: Mapping[date, int], share: float = GAP_SHARE) -> dict[str, Any]:
    """Meses sem dado e o mês com dado de menor parcela da mediana (a folga até o limiar)."""
    shares = month_shares(monthly)
    real = {m: s for m, s in shares.items() if s >= share}
    weakest = min(real, key=lambda m: (real[m], m)) if real else None
    return {
        "meses_sem_dado": [m.isoformat() for m in sorted(set(shares) - set(real))],
        "mes_real_mais_fraco": None
        if weakest is None
        else {
            "mes": weakest.isoformat(),
            "trechos": monthly.get(weakest, 0),
            "parcela_da_mediana": real[weakest],
        },
    }
