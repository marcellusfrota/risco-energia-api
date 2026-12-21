"""Bloco B da página da distribuidora: o caráter das interrupções (itens 2, 4, 5 e 6).

Funções puras sobre os agregados de `distributor_inputs` (nome de tabela ou `read_parquet`),
sempre dentro do período da ficha publicada. Total zero ou ausente dá `None`: a página mostra
"sem dado" em vez de uma parcela inventada.
"""

from typing import Any

import duckdb

from risco_energia_ce.normalization.trechos import CLASS_PLANNED, CLASS_UNPLANNED
from risco_energia_ce.product.distributor_inputs import EXPURGO_GROUPS, OTHER_EXPURGO, Window

WORST_DAYS = 10
# Durações longas da página: acima de 4 h e acima de 24 h (teto do minuto, desigualdade estrita).
LONG_DURATIONS_MIN = (240, 1440)
SHARE_DIGITS = 4

_UNPLANNED = f"classe = '{CLASS_UNPLANNED}'"


def _share(part: float, total: float) -> float:
    return round(part / total, SHARE_DIGITS)


def expurgo_shares(
    con: duckdb.DuckDBPyConnection, hours: str, window: Window
) -> dict[str, float] | None:
    """Parcela das horas-consumidor não programadas em cada grupo de expurgo."""
    rows = con.execute(
        f"SELECT expurgo, sum(uc_horas) FROM {hours} "
        f"WHERE {_UNPLANNED} AND {window.where('hora')} GROUP BY 1"
    ).fetchall()
    by_group = dict.fromkeys(EXPURGO_GROUPS, 0.0)
    for group, value in rows:
        key = group if group in by_group else OTHER_EXPURGO
        by_group[key] += float(value or 0.0)
    total = sum(by_group.values())
    if total <= 0:
        return None
    return {group: _share(value, total) for group, value in by_group.items()}


def worst_days(
    con: duckdb.DuckDBPyConnection, hours: str, window: Window, n: int = WORST_DAYS
) -> dict[str, Any] | None:
    """Os `n` dias com mais horas-consumidor não programadas e a parcela que somam."""
    rows = con.execute(
        f"""
        WITH dias AS (
            SELECT CAST(hora AS DATE) AS dia, sum(uc_horas) AS uc_horas
            FROM {hours}
            WHERE {_UNPLANNED} AND {window.where("hora")}
            GROUP BY 1
        )
        SELECT dia, uc_horas, sum(uc_horas) OVER () AS total
        FROM dias
        ORDER BY uc_horas DESC, dia ASC
        LIMIT {int(n)}
        """
    ).fetchall()
    if not rows or not rows[0][2] or rows[0][2] <= 0:
        return None
    total = float(rows[0][2])
    return {
        "parcela": _share(sum(float(r[1]) for r in rows), total),
        "dias": [{"data": r[0].isoformat(), "parcela": _share(float(r[1]), total)} for r in rows],
    }


def planned_share(con: duckdb.DuckDBPyConnection, hours: str, window: Window) -> float | None:
    """Horas-consumidor programadas sobre as de todas as classes."""
    row = con.execute(
        f"SELECT sum(uc_horas) FILTER (WHERE classe = '{CLASS_PLANNED}'), sum(uc_horas) "
        f"FROM {hours} WHERE {window.where('hora')}"
    ).fetchone()
    if row is None or not row[1] or row[1] <= 0:
        return None
    return _share(float(row[0] or 0.0), float(row[1]))


def start_hours(con: duckdb.DuckDBPyConnection, hours: str, window: Window) -> list[float] | None:
    """Parcela dos afetados por não programadas em cada hora do dia (0 a 23) do início."""
    rows = con.execute(
        f"SELECT hour(hora), sum(afetados) FROM {hours} "
        f"WHERE {_UNPLANNED} AND {window.where('hora')} GROUP BY 1"
    ).fetchall()
    by_hour = [0.0] * 24
    for hour, affected in rows:
        by_hour[int(hour)] += float(affected or 0)
    total = sum(by_hour)
    if total <= 0:
        return None
    return [_share(value, total) for value in by_hour]


def duration_profile(
    con: duckdb.DuckDBPyConnection, durations: str, window: Window
) -> dict[str, Any] | None:
    """Mediana da duração ponderada pelos afetados e parcelas acima de 4 h e de 24 h.

    A mediana é a menor duração (teto do minuto) em que a soma acumulada dos afetados atinge
    a metade do total.
    """
    four_hours, one_day = LONG_DURATIONS_MIN
    row = con.execute(
        f"""
        WITH s AS (
            SELECT duracao_teto_min AS d, sum(afetados) AS w
            FROM {durations}
            WHERE {window.where("mes")}
            GROUP BY 1
        ),
        c AS (
            SELECT d, w, sum(w) OVER (ORDER BY d) AS cum, sum(w) OVER () AS tot FROM s
        )
        SELECT min(d) FILTER (WHERE cum >= tot / 2.0),
               sum(w) FILTER (WHERE d > {four_hours}),
               sum(w) FILTER (WHERE d > {one_day}),
               max(tot)
        FROM c
        """
    ).fetchone()
    if row is None or not row[3] or row[3] <= 0:
        return None
    total = float(row[3])
    return {
        "mediana_min": int(row[0]),
        "parcela_acima_4h": _share(float(row[1] or 0), total),
        "parcela_acima_24h": _share(float(row[2] or 0), total),
    }


def character_block(
    con: duckdb.DuckDBPyConnection, hours: str, durations: str, window: Window
) -> dict[str, Any]:
    """Bloco `carater` da página, sem o rótulo do período (vem da ficha)."""
    return {
        "duracao": duration_profile(con, durations, window),
        "piores_dias": worst_days(con, hours, window),
        "programadas": planned_share(con, hours, window),
        "hora_inicio": start_hours(con, hours, window),
    }
