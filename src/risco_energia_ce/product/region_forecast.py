"""Chance J1D ao vivo de um estado com várias distribuidoras (D-052, D-054 §5.5).

Mesmas peças da avaliação de SP (`modeling/region_evaluation.py`): janelas de todas as
distribuidoras (`region_windows`, sem as que tocam meses sem dado), linhas circuito-dia sem
os meses sem dado (`region_daily`), H3 bruto como variável e um indicador por distribuidora,
com a primeira em ordem alfabética como referência. O ajuste usa tudo o que já foi publicado:
o holdout de SP já foi avaliado (D-053).

Histórico do circuito: os 365 dias até "dados até", sem as linhas dos meses sem dado (D-051);
os dias contados diminuem na mesma medida. `HIPÓTESE` de viés pequeno: o holdout não testou
previsões com um mês faltando no histórico (docs/pendencias.md).
"""

import logging
from collections.abc import Mapping, Sequence
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from risco_energia_ce.errors import DataSchemaError
from risco_energia_ce.modeling.baselines import seasonal_base_rate, structural_parts
from risco_energia_ce.modeling.horizons import USABLE, raw_window_probability
from risco_energia_ce.modeling.ml_models import (
    fit_m1,
    predict_booster,
    window_feature_frame,
    with_indicators,
)
from risco_energia_ce.modeling.panel import HISTORY_DAYS, history_month_days
from risco_energia_ce.modeling.region_windows import DISTRIBUTOR, region_daily, region_windows
from risco_energia_ce.product.forecast import REGIME, current_history, j1_inputs, window_month_days
from risco_energia_ce.product.live_fit import FitMismatchError, LiveFit, check_features

logger = logging.getLogger(__name__)

LABEL = "y_k100"
MODEL = "J1D"


def region_target(
    panel: pd.DataFrame,
    slug: str,
    data_until: date,
    start: date,
    horizon: str,
    missing: Sequence[date],
    label: str = LABEL,
) -> pd.DataFrame:
    """Entradas da janela prevista para os circuitos de uma distribuidora."""
    d = pd.to_datetime(panel["dia"])
    end = pd.Timestamp(data_until)
    month = d.dt.to_period("M").dt.to_timestamp()
    gone = [pd.Timestamp(m) for m in missing]
    keep = (d > end - pd.Timedelta(days=HISTORY_DAYS)) & (d <= end) & ~month.isin(gone)
    recent = panel[keep]
    if recent.empty:
        raise DataSchemaError(f"{slug}: nenhum dia publicado nos 365 dias até {data_until}.")
    target = current_history(recent, data_until, label)
    for column, n in window_month_days(start, horizon).items():
        target[column] = n
    target = target.join(j1_inputs(recent, data_until, start))
    target.insert(0, DISTRIBUTOR, slug)
    return target.reset_index()


def recent_rows(path: Path, data_until: date) -> pd.DataFrame:
    """Linhas do painel nos 365 dias até `data_until`, as únicas que `region_target` usa.

    Ler o painel inteiro (todas as colunas desde 2018) pesava na memória (2026-12-16).
    """
    first = data_until - timedelta(days=HISTORY_DAYS)
    return pd.read_parquet(path, filters=[("dia", ">", first), ("dia", "<=", data_until)])


def region_fit_live(
    panels: Mapping[str, Path],
    horizon: str,
    data_until: date,
    missing: Mapping[str, Sequence[date]],
    label: str = LABEL,
) -> LiveFit:
    """Ajuste J1D com todas as janelas publicadas que terminam até "dados até": taxa base,
    fatores do mês, LightGBM e as distribuidoras (a primeira é a referência)."""
    windows = region_windows(panels, horizon, {}, missing)
    cut = pd.Timestamp(data_until + timedelta(days=1))
    month_days = history_month_days(windows["inicio"], REGIME, windows["ativo_desde"])
    train_w = windows[(windows["fim_exclusivo"] <= cut) & windows[USABLE]]
    if train_w.empty:
        raise DataSchemaError(f"Nenhuma janela de {horizon} termina até {data_until}.")
    daily = region_daily(panels, missing)
    p0, _, factors = structural_parts(daily[daily["dia"] < cut], train_w, REGIME, label)
    del daily
    s_train = seasonal_base_rate(
        p0, train_w, REGIME, label, month_days[train_w.index.to_numpy()], factors
    )
    h_train = raw_window_probability(s_train, train_w, factors)
    levels = sorted(windows[DISTRIBUTOR].unique())
    x_train = with_indicators(
        window_feature_frame(train_w, REGIME, label, p0, h_train), train_w[DISTRIBUTOR], levels
    )
    booster = fit_m1(x_train, train_w[label])
    logger.info(
        "forecast.region_fit horizon=%s data_until=%s train_windows=%d",
        horizon,
        data_until,
        len(train_w),
    )
    return LiveFit(
        MODEL,
        p0,
        factors,
        booster=booster,
        features=tuple(x_train.columns),
        levels=tuple(levels),
    )


def region_predict_live(
    fit: LiveFit,
    panels: Mapping[str, Path],
    horizon: str,
    start: date,
    data_until: date,
    missing: Mapping[str, Sequence[date]],
    label: str = LABEL,
) -> pd.DataFrame:
    """Probabilidade J1D do ajuste `fit`, por circuito, para a janela que começa em `start`."""
    if fit.model != MODEL:
        raise FitMismatchError(f"O ajuste é do modelo {fit.model}, não do {MODEL}.")
    _check_start(start, data_until)
    unknown = sorted(set(panels) - set(fit.levels))
    if unknown:
        raise FitMismatchError(f"Distribuidoras fora do ajuste: {', '.join(unknown)}.")
    target = pd.concat(
        [
            region_target(
                recent_rows(path, data_until),
                slug,
                data_until,
                start,
                horizon,
                missing.get(slug, ()),
                label,
            )
            for slug, path in panels.items()
        ],
        ignore_index=True,
    )
    hist_days = np.stack(target["meses_historico"].to_numpy()).astype(np.int64)
    s_target = seasonal_base_rate(fit.p0, target, REGIME, label, hist_days, fit.factors)
    h_target = raw_window_probability(s_target, target, fit.factors)
    x_target = with_indicators(
        window_feature_frame(target, REGIME, label, fit.p0, h_target),
        target[DISTRIBUTOR],
        fit.levels,
    )
    probability = predict_booster(check_features(fit, x_target), x_target)
    out = pd.DataFrame(
        {
            DISTRIBUTOR: target[DISTRIBUTOR].to_numpy(),
            "alimentador": target["alimentador"].to_numpy(),
            "probabilidade": probability,
        }
    )
    logger.info(
        "forecast.region horizon=%s start=%s data_until=%s circuits=%d mean=%.3f",
        horizon,
        start,
        data_until,
        len(out),
        float(out["probabilidade"].mean()),
    )
    return out.sort_values([DISTRIBUTOR, "alimentador"], ignore_index=True)


def _check_start(start: date, data_until: date) -> None:
    if start <= data_until:
        raise DataSchemaError(
            f"A janela ({start}) precisa começar depois dos dados ({data_until})."
        )


def region_forecast_live(
    panels: Mapping[str, Path],
    horizon: str,
    start: date,
    data_until: date,
    missing: Mapping[str, Sequence[date]],
    label: str = LABEL,
) -> pd.DataFrame:
    """Probabilidade J1D por circuito para a janela que começa em `start`."""
    _check_start(start, data_until)
    fit = region_fit_live(panels, horizon, data_until, missing, label)
    return region_predict_live(fit, panels, horizon, start, data_until, missing, label)
