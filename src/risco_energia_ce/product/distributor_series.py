"""Bloco A da página da distribuidora: a série desde 2018 (itens 1, 3 e 4 por ano).

Os anos completos trazem horas sem energia e interrupções por consumidor (não programadas),
a parcela dos piores dias e a divisão por grupo de expurgo. O ano em curso não entra na série:
ele vai para `recente`, comparado com os mesmos meses do ano anterior. Um mês sem dado em
qualquer um dos dois anos sai dos dois lados, para a comparação não medir o buraco.

O número de consumidores é o atual (o da ficha) em todos os anos: a série mostra a ordem de
grandeza e a tendência, não o indicador oficial de cada ano.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

import duckdb

from risco_energia_ce.normalization.trechos import CLASS_UNPLANNED
from risco_energia_ce.product.distributor_character import expurgo_shares, worst_days
from risco_energia_ce.product.distributor_inputs import Window
from risco_energia_ce.product.reliability import complete_months_end
from risco_energia_ce.product.site import MONTHS_PT

HOURS_DIGITS = 1
INTERRUPTIONS_DIGITS = 2


@dataclass(frozen=True)
class SeriesWindows:
    """Janelas da série: anos completos e, se o ano em curso começou, a comparação."""

    years: tuple[tuple[int, Window], ...]
    recent_year: int | None
    current: Window | None
    previous: Window | None
    gap_months: tuple[int, ...]
    label: str | None


def _month_starts(months: Sequence[date]) -> list[date]:
    return sorted({m.replace(day=1) for m in months})


def series_windows(data_until: date, first_year: int, missing: Sequence[date]) -> SeriesWindows:
    """Janelas da série até o último mês completo de `data_until`."""
    end = complete_months_end(data_until)
    last_month = (end - timedelta(days=1)).replace(day=1)
    last_full_year = last_month.year if last_month.month == 12 else last_month.year - 1
    years = tuple(
        (y, Window(date(y, 1, 1), date(y + 1, 1, 1))) for y in range(first_year, last_full_year + 1)
    )
    if last_month.month == 12:
        return SeriesWindows(years, None, None, None, (), None)

    recent_year = last_month.year
    gap_months = tuple(
        sorted(
            {
                m.month
                for m in _month_starts(missing)
                if m.year in (recent_year, recent_year - 1) and m.month <= last_month.month
            }
        )
    )

    def window(year: int) -> Window:
        excluded = tuple(date(year, m, 1) for m in gap_months)
        return Window(date(year, 1, 1), date(year, last_month.month + 1, 1), excluded)

    label = (
        MONTHS_PT[0]
        if last_month.month == 1
        else f"{MONTHS_PT[0]} a {MONTHS_PT[last_month.month - 1]}"
    )
    return SeriesWindows(
        years, recent_year, window(recent_year), window(recent_year - 1), gap_months, label
    )


def _per_customer(
    con: duckdb.DuckDBPyConnection, hours: str, uc_total: int, window: Window
) -> dict[str, Any]:
    """Horas e interrupções não programadas por consumidor; `None` se a janela não tem linhas."""
    row = con.execute(
        f"SELECT count(*), sum(uc_horas), sum(afetados) FROM {hours} "
        f"WHERE classe = '{CLASS_UNPLANNED}' AND {window.where('hora')}"
    ).fetchone()
    if row is None or not row[0]:
        return {"horas": None, "interrupcoes": None}
    return {
        "horas": round(float(row[1] or 0.0) / uc_total, HOURS_DIGITS),
        "interrupcoes": round(float(row[2] or 0) / uc_total, INTERRUPTIONS_DIGITS),
    }


def series_block(
    con: duckdb.DuckDBPyConnection,
    hours: str,
    uc_total: int,
    windows: SeriesWindows,
    missing: Sequence[date],
) -> dict[str, Any]:
    """Bloco `serie` da página: `{"anos": [...], "recente": {...} | None}`."""
    if uc_total <= 0:
        raise ValueError(f"uc_total precisa ser positivo, veio {uc_total}.")
    months = _month_starts(missing)
    anos = []
    for year, window in windows.years:
        worst = worst_days(con, hours, window)
        anos.append(
            {
                "ano": year,
                **_per_customer(con, hours, uc_total, window),
                "meses_sem_dado": [m.isoformat() for m in months if m.year == year],
                "piores_dias_parcela": worst["parcela"] if worst else None,
                "expurgo": expurgo_shares(con, hours, window),
            }
        )

    recente = None
    if windows.recent_year is not None and windows.current and windows.previous:
        recente = {
            "ano": windows.recent_year,
            "rotulo": windows.label,
            "meses_fora": list(windows.gap_months),
            "atual": {
                **_per_customer(con, hours, uc_total, windows.current),
                "expurgo": expurgo_shares(con, hours, windows.current),
            },
            "anterior": {
                "ano": windows.recent_year - 1,
                **_per_customer(con, hours, uc_total, windows.previous),
                "expurgo": expurgo_shares(con, hours, windows.previous),
            },
        }
    return {"anos": anos, "recente": recente}
