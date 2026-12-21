"""Bloco D da página da distribuidora: a qualidade dos dados (itens 11 e 12) e o retrato.

Por ano: os trechos lidos, os quase-duplicados (D-046), os que não chegam a um circuito com
rede e os mantidos, mais as causas fora dos grupos da ficha e os códigos de linha repetidos.
O acerto do município vem do ano em que o arquivo traz o código do IBGE (2026). O atraso de
publicação mede o último mês com volume contra a data do retrato do arquivo mais recente.
"""

from collections.abc import Mapping, Sequence
from datetime import date
from pathlib import Path
from typing import Any

import duckdb

from risco_energia_ce.errors import DataSchemaError
from risco_energia_ce.geo.municipality_coverage import MUNICIPALITY_YEAR, municipality_evidence
from risco_energia_ce.modeling.region_inputs import count_by_year, unique_trechos_sql, year_counts
from risco_energia_ce.profiling.columns import parquet_relation
from risco_energia_ce.validation.interruption_profile import (
    cause_coverage,
    last_month_with_volume,
    publication_lag,
    trechos_by_year,
)
from risco_energia_ce.validation.month_gaps import missing_months, monthly_counts


def _merge_years(
    parts: Sequence[tuple[Path, Mapping[str, Any]]],
) -> dict[str, Any]:
    merged: dict[str, Any] = {}
    for path, per_year in parts:
        repeated = sorted(set(merged) & set(per_year))
        if repeated:
            raise DataSchemaError(f"{path.name}: anos já lidos em outro arquivo: {repeated}.")
        merged.update(per_year)
    return dict(sorted(merged.items()))


def network_counts(
    con: duckdb.DuckDBPyConnection, trechos: Sequence[Path], circuits_geo: Path
) -> dict[str, dict[str, int]]:
    """Regra do Ceará: mantido é o trecho único cujo alimentador tem rede (`CTMT`)."""
    geo = parquet_relation(circuits_geo)
    parts = []
    for path in trechos:
        unique = f"({unique_trechos_sql(con, path)})"
        kept = f"(SELECT * FROM {unique} WHERE alimentador IN (SELECT CTMT FROM {geo}))"
        parts.append(
            (
                path,
                year_counts(
                    count_by_year(con, parquet_relation(path)),
                    count_by_year(con, unique),
                    count_by_year(con, kept),
                ),
            )
        )
    return _merge_years(parts)


def _monthly(con: duckdb.DuckDBPyConnection, trechos: Path, year: int) -> dict[int, int]:
    rows = con.execute(
        f"SELECT month(inicio), count(*) FROM {parquet_relation(trechos)} "
        f"WHERE ano = {int(year)} GROUP BY 1 ORDER BY 1"
    ).fetchall()
    return {int(m): int(n) for m, n in rows}


def _publication(
    con: duckdb.DuckDBPyConnection, trechos: Path, year: int, snapshot: date | None
) -> dict[str, Any]:
    if snapshot is None:
        month = last_month_with_volume(_monthly(con, trechos, year))
        retrato, atraso = None, None
    else:
        lag = publication_lag(con, trechos, year, snapshot)
        month, retrato, atraso = lag["ultimo_mes_com_volume"], lag["retrato"], lag["atraso_dias"]
    return {
        "retrato": retrato,
        "ultimo_mes_publicado": f"{year}-{month:02d}" if month else None,
        "atraso_dias": atraso,
    }


def quality_record(
    con: duckdb.DuckDBPyConnection,
    trechos: Sequence[Path],
    counts: Mapping[str, Mapping[str, int]],
    ibge_prefix: str,
    snapshot: date | None,
    first_year: int,
) -> dict[str, Any]:
    """Registro de qualidade: `{"por_ano", "acerto_municipio", "publicacao"}`."""
    profiles = [(p, trechos_by_year(con, p)) for p in trechos]
    profile = _merge_years(profiles)
    file_of = {int(y): p for p, per_year in profiles for y in per_year if y.isdigit()}

    por_ano = []
    for key in sorted(counts):
        if not key.isdigit() or int(key) < first_year:
            continue
        year = int(key)
        path = file_of.get(year)
        uncovered = sum(cause_coverage(con, path, [year])["sem_grupo"].values()) if path else None
        repeated = profile[key]["codigo_repetido"] if key in profile else None
        por_ano.append(
            {
                "ano": year,
                **counts[key],
                "causas_sem_grupo": uncovered,
                "codigos_repetidos": repeated,
            }
        )

    acerto = None
    if MUNICIPALITY_YEAR in file_of:
        ev = municipality_evidence(con, file_of[MUNICIPALITY_YEAR], ibge_prefix, MUNICIPALITY_YEAR)
        acerto = {"ano": MUNICIPALITY_YEAR, "acertos": ev["acerto"], "total": ev["acerto_den"]}

    years = [y for y in file_of if y >= first_year]
    publicacao = (
        _publication(con, file_of[max(years)], max(years), snapshot)
        if years
        else {"retrato": None, "ultimo_mes_publicado": None, "atraso_dias": None}
    )
    return {"por_ano": por_ano, "acerto_municipio": acerto, "publicacao": publicacao}


def missing_since(
    con: duckdb.DuckDBPyConnection, trechos: Sequence[Path], start: date, end: date
) -> list[date]:
    """Meses sem dado (D-047) de `start` até antes de `end`, juntando os arquivos."""
    monthly: dict[date, int] = {}
    for path in trechos:
        for month, n in monthly_counts(con, path, start, end).items():
            monthly[month] = monthly.get(month, 0) + n
    return missing_months(monthly)
