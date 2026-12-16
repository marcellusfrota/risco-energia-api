"""Período da ficha de um estado com várias distribuidoras (D-054 §5.3 e §5.4).

- "Dados até": o último dia do último mês de competência publicado por todas as
  distribuidoras. Um trecho que começa depois disso fica para a próxima versão.
- Ficha: os meses completos entre os 12 mais recentes até "dados até", a partir de um piso,
  sem os meses sem dado (D-051) de qualquer distribuidora. Todas as cidades usam o mesmo
  período, sem anualizar.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import duckdb

from risco_energia_ce.errors import DataSchemaError
from risco_energia_ce.product.reliability import complete_months_end
from risco_energia_ce.product.site import MONTHS_PT, period_meta
from risco_energia_ce.profiling.columns import parquet_relation


def _next_month(m: date) -> date:
    return date(m.year + 1, 1, 1) if m.month == 12 else date(m.year, m.month + 1, 1)


def _months_back(m: date, n: int) -> date:
    index = m.year * 12 + (m.month - 1) - n
    return date(index // 12, index % 12 + 1, 1)


def competence_until(con: duckdb.DuckDBPyConnection, extracts: Sequence[Path]) -> date:
    """Último dia do mês de competência mais recente publicado por todos os extratos."""
    latest: list[int] = []
    for path in extracts:
        row = con.execute(
            "SELECT max(CAST(AnoCompetencia AS INTEGER) * 100 + CAST(MesCompetencia AS INTEGER)) "
            f"FROM {parquet_relation(path)}"
        ).fetchone()
        if not row or row[0] is None:
            raise DataSchemaError(f"{path.name}: extrato sem competência.")
        latest.append(int(row[0]))
    ym = min(latest)
    return _next_month(date(ym // 100, ym % 100, 1)) - timedelta(days=1)


@dataclass(frozen=True)
class SheetMonths:
    start: date
    end: date  # exclusivo
    months: tuple[date, ...]
    excluded: tuple[date, ...]


def sheet_months(
    data_until: date,
    missing: Mapping[str, Sequence[date]],
    floor: date | None,
    window: int = 12,
) -> SheetMonths:
    """Meses da ficha: completos, até `window` para trás, desde `floor`, sem meses sem dado."""
    end = complete_months_end(data_until)
    start = _months_back(end, window)
    if floor is not None:
        start = max(start, floor)
    gone = {m for months in missing.values() for m in months}
    months: list[date] = []
    excluded: list[date] = []
    m = start
    while m < end:
        (excluded if m in gone else months).append(m)
        m = _next_month(m)
    return SheetMonths(start, end, tuple(months), tuple(excluded))


def month_label(m: date) -> str:
    return f"{MONTHS_PT[m.month - 1]} de {m.year}"


def sheet_meta(sheet: SheetMonths, profile: tuple[date, date], data_until: date) -> dict[str, Any]:
    """`period_meta` de hoje, mais a contagem de meses e os meses fora da ficha."""
    meta = period_meta((sheet.start, sheet.end), profile, data_until)
    meta["ficha"] = {
        **meta["ficha"],
        "meses": len(sheet.months),
        "meses_fora": [m.isoformat() for m in sheet.excluded],
        "meses_fora_rotulo": ", ".join(month_label(m) for m in sheet.excluded) or None,
    }
    return meta
