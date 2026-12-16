"""Validação e holdout de um estado (desenho da Fase 2 §6; D-051).

Mesma receita do Ceará (`docs/fase1_benchmark.md` §6.1 e §7.1), treinada com todas as
janelas utilizáveis do estado. As métricas saem em dois universos: o publicado (circuitos dos
municípios com ficha própria, D-049), que decide o gate, e o estado inteiro, como
informação. No rótulo principal e no regime operacional, também por distribuidora (universo
publicado) e a comparação pré-registrada J1D contra J1.
"""

from collections.abc import Mapping, Sequence
from datetime import date
from typing import Any

import numpy as np
import pandas as pd

from risco_energia_ce.modeling.horizons import (
    HORIZONS,
    INDICATOR_MODEL,
    ML_MODEL,
    MODELS,
    compare_ml,
    predict_month,
    score_predictions,
)
from risco_energia_ce.modeling.panel import history_month_days
from risco_energia_ce.modeling.protocol import LABELS, REGIMES, check_months
from risco_energia_ce.modeling.region_windows import DISTRIBUTOR, PUBLISHED

UNIVERSES = ("publicado", "estado")
PRIMARY = ("operacional", "y_k100")


def _section(
    frame: pd.DataFrame,
    label: str,
    models: Sequence[str],
    reps: int,
    months: Sequence[date],
) -> dict[str, Any]:
    """Métricas de um conjunto de janelas avaliadas: contagens por mês e o conjunto."""
    y = frame[label].to_numpy(np.float64)
    groups = frame["inicio"].astype(str).to_numpy()
    preds = {m: frame[f"p_{m}"].to_numpy(np.float64) for m in models}
    per_month = [
        {
            "mes": m.isoformat(),
            "janelas": int((frame["mes"] == m).sum()),
            "positivas": int(frame.loc[frame["mes"] == m, label].sum()),
        }
        for m in months
    ]
    return {
        "por_mes": per_month,
        "validacao": score_predictions(y, preds, groups, reps),
        "J1_vs_H4": compare_ml(y, preds[ML_MODEL], preds["H4"], groups, reps),
    }


def evaluate_region(
    daily: pd.DataFrame,
    windows: Mapping[str, pd.DataFrame],
    months: Sequence[date],
    distributors: Sequence[str],
    *,
    bootstrap_reps: int,
    allow_holdout: bool = False,
    with_variant: bool = True,
) -> dict[str, Any]:
    """B0, H1–H4, J1 (e J1D com `with_variant`) por horizonte, regime e rótulo, mês a mês.

    `windows`: janelas de `region_windows` por horizonte. `daily`: `region_daily`.
    """
    check_months(tuple(months), allow_holdout)
    models = (*MODELS, ML_MODEL, *((INDICATOR_MODEL,) if with_variant else ()))
    out: dict[str, Any] = {
        "meses": [m.isoformat() for m in months],
        "universos": {u: {"resultados": {}} for u in UNIVERSES},
        "por_distribuidora": {},
        "J1D_vs_J1": {},
    }
    for horizon in HORIZONS:
        w = windows[horizon]
        for regime in REGIMES:
            month_days = history_month_days(w["inicio"], regime, w["ativo_desde"])
            for label in LABELS:
                frames = []
                for month in months:
                    run = predict_month(
                        daily,
                        w,
                        month_days,
                        month,
                        regime,
                        label,
                        allow_holdout=allow_holdout,
                        with_ml=True,
                        indicator=DISTRIBUTOR if with_variant else None,
                    )
                    f = run.windows[[DISTRIBUTOR, "alimentador", "inicio", PUBLISHED, label]].copy()
                    f["mes"] = month
                    for m in models:
                        f[f"p_{m}"] = run.preds[m]
                    frames.append(f)
                pred = pd.concat(frames, ignore_index=True)
                key = f"{horizon}/{regime}/{label}"
                published = pred[pred[PUBLISHED]]
                for universe, frame in (("publicado", published), ("estado", pred)):
                    out["universos"][universe]["resultados"][key] = _section(
                        frame, label, models, bootstrap_reps, months
                    )
                if (regime, label) != PRIMARY:
                    continue
                out["por_distribuidora"][horizon] = {
                    slug: _section(
                        published[published[DISTRIBUTOR] == slug],
                        label,
                        models,
                        bootstrap_reps,
                        months,
                    )
                    for slug in distributors
                    if (published[DISTRIBUTOR] == slug).any()
                }
                if with_variant:
                    out["J1D_vs_J1"][horizon] = compare_ml(
                        published[label].to_numpy(np.float64),
                        published[f"p_{INDICATOR_MODEL}"].to_numpy(np.float64),
                        published[f"p_{ML_MODEL}"].to_numpy(np.float64),
                        published["inicio"].astype(str).to_numpy(),
                        bootstrap_reps,
                    )
    return out
