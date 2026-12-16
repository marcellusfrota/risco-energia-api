"""Janelas e linhas diárias de um estado com várias distribuidoras (desenho da Fase 2 §6).

O painel é montado por distribuidora; as janelas de todas treinam juntas (todos os circuitos
com circuito único na BDGD). Cada janela leva a distribuidora e se o circuito é publicado
(município dominante com ficha própria, D-049). Os meses sem dado de uma distribuidora
(D-051) saem das linhas diárias, e as janelas que os usam ficam fora do treino e da
avaliação.
"""

from collections.abc import Mapping, Sequence
from datetime import date
from pathlib import Path

import pandas as pd
import pyarrow.compute as pc
import pyarrow.parquet as pq

from risco_energia_ce.modeling.horizons import USABLE, window_table
from risco_energia_ce.modeling.panel import HISTORY_DAYS

DISTRIBUTOR = "distribuidora"
PUBLISHED = "publicado"
# Colunas do painel que as janelas não usam: só pesariam na memória.
UNUSED_PANEL_COLUMNS = ("mes", "afetados", "trechos", "y_qualquer")
DAILY_COLUMNS = ["dia", "mes_do_ano", "y_k100", "y_k1000"]
# Circuitos por lote ao montar as janelas. `window_table` copia o painel e agrupa todas as
# linhas: com a Enel SP inteira (5,9 milhões de linhas) o processo comprometia uns 5 GB e o
# Windows esticava o arquivo de paginação no C: (2026-12-16). Cada circuito é independente
# nessa conta, então o resultado em lotes é o mesmo.
WINDOW_BATCH_CIRCUITS = 200


def published_circuits(circuits: pd.DataFrame, passing: set[str]) -> dict[str, set[str]]:
    """Circuitos publicados por distribuidora: os de município dominante que passa (D-049).

    `circuits`: `circuitos_municipio.parquet` (distribuidora, alimentador, municipio_ibge).
    """
    chosen = circuits[circuits["municipio_ibge"].isin(passing)]
    return {str(slug): set(g["alimentador"]) for slug, g in chosen.groupby(DISTRIBUTOR)}


def uses_missing_month(windows: pd.DataFrame, missing: Mapping[str, Sequence[date]]) -> pd.Series:
    """Janela cujo período usado toca um mês sem dado da sua distribuidora.

    Período usado: do 1º dia do histórico operacional (365 dias até o fim de M−2, sendo M o
    mês do início da janela) até o fim da janela. O histórico do oráculo começa depois, então
    a mesma máscara vale nos dois regimes.
    """
    start_month = windows["inicio"].dt.to_period("M")
    cut = (start_month - 1).dt.to_timestamp() - pd.Timedelta(days=1)  # fim de M−2
    first = cut - pd.Timedelta(days=HISTORY_DAYS - 1)
    hit = pd.Series(False, index=windows.index)
    for slug, months in missing.items():
        mine = windows[DISTRIBUTOR] == slug
        for month in months:
            lo = pd.Timestamp(month)
            hi = lo + pd.offsets.MonthBegin(1)
            hit |= mine & (first < hi) & (windows["fim_exclusivo"] > lo)
    return hit


def panel_windows(path: Path, horizon: str, batch: int = WINDOW_BATCH_CIRCUITS) -> pd.DataFrame:
    """`window_table` de um painel, montada em lotes de circuitos em ordem (mesmo resultado)."""
    columns = [c for c in pq.read_schema(path).names if c not in UNUSED_PANEL_COLUMNS]
    names = pq.read_table(path, columns=["alimentador"]).column("alimentador")
    circuits = sorted(pc.unique(pc.drop_null(names)).to_pylist())
    if not circuits:
        return window_table(pd.read_parquet(path, columns=columns), horizon)
    parts = [
        window_table(
            pd.read_parquet(
                path, columns=columns, filters=[("alimentador", "in", circuits[i : i + batch])]
            ),
            horizon,
        )
        for i in range(0, len(circuits), batch)
    ]
    return pd.concat(parts, ignore_index=True)


def region_windows(
    panels: Mapping[str, Path],
    horizon: str,
    published: Mapping[str, set[str]],
    missing: Mapping[str, Sequence[date]],
) -> pd.DataFrame:
    """Janelas inteiras de todas as distribuidoras, na ordem de `panels`, com índice
    posicional (alinhado a `history_month_days`)."""
    parts = []
    for slug, path in panels.items():
        w = panel_windows(path, horizon)
        w.insert(0, DISTRIBUTOR, slug)
        w[PUBLISHED] = w["alimentador"].isin(published.get(slug, set()))
        parts.append(w)
    out = pd.concat(parts, ignore_index=True)
    out[USABLE] = ~uses_missing_month(out, missing)
    return out


def region_daily(panels: Mapping[str, Path], missing: Mapping[str, Sequence[date]]) -> pd.DataFrame:
    """Linhas circuito-dia (dia, mês do ano e rótulos), sem os meses sem dado, para B0 e os
    fatores do mês."""
    parts = []
    for slug, path in panels.items():
        d = pd.read_parquet(path, columns=DAILY_COLUMNS)
        d["dia"] = pd.to_datetime(d["dia"])
        gone = [pd.Timestamp(m) for m in missing.get(slug, ())]
        month = d["dia"].dt.to_period("M").dt.to_timestamp()
        kept = d[~month.isin(gone)]
        parts.append(kept.astype({"mes_do_ano": "int8", "y_k100": "int8", "y_k1000": "int8"}))
    return pd.concat(parts, ignore_index=True)


def window_counts(windows: pd.DataFrame) -> dict[str, int]:
    """Janelas e circuitos: total, utilizáveis e publicados."""
    circuits = windows[[DISTRIBUTOR, "alimentador", PUBLISHED]].drop_duplicates()
    return {
        "janelas": len(windows),
        "utilizaveis": int(windows[USABLE].sum()),
        "publicadas": int(windows[PUBLISHED].sum()),
        "circuitos": len(circuits),
        "circuitos_publicados": int(circuits[PUBLISHED].sum()),
    }
