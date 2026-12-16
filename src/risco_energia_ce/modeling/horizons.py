"""Horizontes do produto: semana ISO e mês civil (SPECS §6.1.2; docs/fase1_benchmark.md §6).

Tudo o que entra na probabilidade de uma janela vem do `as_of` (00:00 do primeiro dia): a
taxa do circuito é lida na linha do primeiro dia; os demais dias só contribuem com o fator do
mês do ano, que é calendário.
"""

import logging
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any

import numpy as np
import numpy.typing as npt
import pandas as pd

from risco_energia_ce.modeling.baselines import seasonal_base_rate, structural_parts
from risco_energia_ce.modeling.metrics import (
    average_precision,
    bootstrap_by_day,
    brier,
    calibration_table,
    ece,
    roc_auc,
)
from risco_energia_ce.modeling.ml_models import (
    fit_predict,
    window_feature_frame,
    with_indicators,
)
from risco_energia_ce.modeling.panel import history_month_days
from risco_energia_ce.modeling.protocol import (
    HOLDOUT_MONTHS,
    LABELS,
    REGIMES,
    VALIDATION_MONTHS,
    check_months,
    training_end,
)

logger = logging.getLogger(__name__)

HORIZONS = ("semana", "mes")
MODELS = ("B0", "H1", "H2", "H3", "H4")
ML_MODEL = "J1"  # LightGBM por janela (docs/fase1_benchmark.md §6.1)
INDICATOR_MODEL = "J1D"  # J1 com indicadores da distribuidora (variante pré-registrada, D-051)
USABLE = "utilizavel"  # coluna opcional das janelas: só as marcadas treinam e são avaliadas
# Rede e calendário lidos no 1º dia da janela (além do histórico `op_*`/`or_*`).
FIRST_DAY_COLUMNS = (
    "ativo_desde",
    "log_uc",
    "comprimento_km",
    "envoltoria_km2",
    "frac_urbano",
    "n_transformadores",
    "dia_semana",
)
# Regra de troca de H4 por J1: ECE de J1 até 0,01 acima da de H4 (§6.1).
ECE_TOLERANCE = 0.01
CALIBRATION_BINS = 10
CALIBRATION_PSEUDO = 5.0
BOOTSTRAP_REPS = 200
SEED = 42
FloatArray = npt.NDArray[np.float64]


def window_start(days: pd.Series, horizon: str) -> pd.Series:
    """Primeiro dia da janela de cada dia: segunda-feira da semana ISO ou dia 1º do mês."""
    d = pd.to_datetime(days)
    if horizon == "semana":
        return (d - pd.to_timedelta(d.dt.day_of_week, unit="D")).dt.normalize()
    if horizon == "mes":
        return d.dt.to_period("M").dt.to_timestamp()
    raise ValueError(f"Horizonte desconhecido: {horizon}")


def window_table(panel: pd.DataFrame, horizon: str) -> pd.DataFrame:
    """Uma linha por circuito e janela inteira, com rótulos, dias por mês e o histórico do 1º dia.

    Colunas de dias por mês: `dias_m{1..12}` (quantos dias da janela caem em cada mês do ano).
    """
    p = panel.copy()
    p["dia_ts"] = pd.to_datetime(p["dia"])
    p["inicio"] = window_start(p["dia"], horizon)
    keys = ["alimentador", "inicio"]
    w = p.groupby(keys).agg(
        dias=("dia_ts", "size"),
        fim=("dia_ts", "max"),
        y_k100=("y_k100", "max"),
        y_k1000=("y_k1000", "max"),
    )
    starts = w.index.get_level_values("inicio")
    expected = 7 if horizon == "semana" else starts.days_in_month
    w = w[w["dias"].to_numpy() == np.asarray(expected)]  # só janelas inteiras
    month_days = p.pivot_table(
        index=keys, columns="mes_do_ano", values="dia_ts", aggfunc="size", fill_value=0
    ).reindex(columns=range(1, 13), fill_value=0)
    month_days.columns = [f"dias_m{m}" for m in month_days.columns]
    history = [c for c in p.columns if c.startswith(("op_", "or_")) or c in FIRST_DAY_COLUMNS]
    first = p[p["dia_ts"] == p["inicio"]].set_index(keys)[[*history, "mes_do_ano"]]
    w = w.join(month_days, how="left").join(first, how="inner").reset_index()
    w["fim_exclusivo"] = w["fim"] + pd.Timedelta(days=1)
    return w.sort_values(keys, ignore_index=True)


def raw_window_probability(
    b1: pd.Series, windows: pd.DataFrame, factors: dict[int, float]
) -> FloatArray:
    """H1 = 1 − ∏ (1 − min(1, B1 × fator do mês)), sobre os dias da janela."""
    log_survival = np.zeros(len(windows))
    b1v = b1.to_numpy(np.float64)
    for m in range(1, 13):
        n = windows[f"dias_m{m}"].to_numpy(np.float64)
        p_day = np.clip(b1v * factors.get(m, 1.0), 0.0, 1.0 - 1e-12)
        log_survival += n * np.log1p(-p_day)
    return np.asarray(1.0 - np.exp(log_survival), dtype=np.float64)


def fit_binning(score: FloatArray, y: FloatArray, prior: float) -> tuple[FloatArray, FloatArray]:
    """Faixas de mesma contagem do score no treino e a probabilidade suavizada de cada faixa."""
    edges = np.unique(np.quantile(score, np.linspace(0, 1, CALIBRATION_BINS + 1)[1:-1]))
    bins = np.searchsorted(edges, score, side="right")
    n_bins = len(edges) + 1
    pos = np.bincount(bins, weights=y, minlength=n_bins)
    cnt = np.bincount(bins, minlength=n_bins).astype(np.float64)
    prob = (pos + CALIBRATION_PSEUDO * prior) / (cnt + CALIBRATION_PSEUDO)
    return edges, prob


def apply_binning(score: FloatArray, edges: FloatArray, prob: FloatArray) -> FloatArray:
    return np.asarray(prob[np.searchsorted(edges, score, side="right")], dtype=np.float64)


def _pooled(
    y: FloatArray, p: FloatArray, groups: npt.NDArray[Any], ref: FloatArray, reps: int
) -> dict[str, Any]:
    b, b_ref = brier(y, p), brier(y, ref)
    return {
        "janelas": len(y),
        "positivas": int(y.sum()),
        "prevalencia": float(y.mean()),
        "roc_auc": roc_auc(y, p),
        "pr_auc": average_precision(y, p),
        "brier": b,
        "brier_ic95": bootstrap_by_day(y, p, groups, brier, reps, SEED),
        "brier_skill_vs_B0": 1 - b / b_ref if b_ref > 0 else float("nan"),
        # Diferença pareada de Brier (modelo − B0): abaixo de zero é ganho sobre a referência.
        "brier_dif_vs_B0_ic95": bootstrap_by_day(
            y, np.column_stack([p, ref]), groups, _brier_difference, reps, SEED
        ),
        "ece": ece(y, p, CALIBRATION_BINS),
        "media_prevista": float(p.mean()),
        "calibracao": calibration_table(y, p, CALIBRATION_BINS),
    }


def _brier_difference(y: FloatArray, pair: FloatArray) -> float:
    """Brier da 1ª coluna menos o da 2ª (diferença pareada, para o bootstrap)."""
    return brier(y, pair[:, 0]) - brier(y, pair[:, 1])


def compare_ml(
    y: FloatArray, ml: FloatArray, ref: FloatArray, groups: npt.NDArray[Any], reps: int
) -> dict[str, Any]:
    """J1 contra H4 pela regra de §6.1: Brier menor com IC da diferença abaixo de zero e ECE
    no máximo `ECE_TOLERANCE` acima."""
    diff = _brier_difference(y, np.column_stack([ml, ref]))
    low, high = bootstrap_by_day(
        y, np.column_stack([ml, ref]), groups, _brier_difference, reps, SEED
    )
    ece_diff = ece(y, ml, CALIBRATION_BINS) - ece(y, ref, CALIBRATION_BINS)
    return {
        "diferenca_brier": diff,
        "diferenca_brier_ic95": (low, high),
        "diferenca_ece": ece_diff,
        "regra_atendida": bool(high < 0 and ece_diff <= ECE_TOLERANCE),
    }


@dataclass(frozen=True)
class MonthPrediction:
    """Previsões das janelas que começam num mês avaliado."""

    windows: pd.DataFrame  # janelas avaliadas, com o índice de `window_table`
    preds: dict[str, FloatArray]  # probabilidade de cada modelo, alinhada a `windows`
    info: dict[str, Any]  # mês, janelas de treino, avaliadas, positivas e prevalência diária


def predict_month(
    daily: pd.DataFrame,
    windows: pd.DataFrame,
    month_days: npt.NDArray[np.int64],
    month: date,
    regime: str,
    label: str,
    *,
    allow_holdout: bool = False,
    with_ml: bool = False,
    indicator: str | None = None,
) -> MonthPrediction:
    """B0 e H1–H4 (J1 com `with_ml`; J1D também, com `indicator`) para as janelas de `month`.

    `daily`: linhas circuito-dia com `dia`, `mes_do_ano` e o rótulo (prevalência e fatores do
    mês). `windows`: saída de `window_table`, com índice posicional alinhado às linhas de
    `month_days`. Com a coluna `utilizavel`, só as janelas marcadas treinam e são avaliadas.
    O treino usa só o que se sabe no corte do regime.
    """
    check_months((month,), allow_holdout)
    end = pd.Timestamp(training_end(month, regime))
    start_m = pd.Timestamp(month)
    next_m = start_m + pd.offsets.MonthBegin(1)
    usable = windows[USABLE] if USABLE in windows else pd.Series(True, index=windows.index)
    train_daily = daily[pd.to_datetime(daily["dia"]) < end]
    train_w = windows[(windows["fim_exclusivo"] <= end) & usable]
    # Janelas que começam no mês e terminam antes do holdout (uma semana que começa em 29/06 e
    # vai até julho fica de fora).
    limit = (
        pd.Timestamp(min(HOLDOUT_MONTHS)) if not allow_holdout else windows["fim_exclusivo"].max()
    )
    ev = windows[
        (windows["inicio"] >= start_m)
        & (windows["inicio"] < next_m)
        & (windows["fim_exclusivo"] <= limit)
        & usable
    ]
    p0_day, b1_train, factors = structural_parts(train_daily, train_w, regime, label)
    _, b1_ev, _ = structural_parts(train_daily, ev, regime, label)
    s_train = seasonal_base_rate(p0_day, train_w, regime, label, month_days[train_w.index], factors)
    s_ev = seasonal_base_rate(p0_day, ev, regime, label, month_days[ev.index], factors)
    y_train = train_w[label].to_numpy(np.float64)
    prior = float(y_train.mean())
    preds: dict[str, FloatArray] = {"B0": np.full(len(ev), prior)}
    raw_scores: dict[str, tuple[FloatArray, FloatArray]] = {}
    for raw, calibrated, base_train, base_ev in (
        ("H1", "H2", b1_train, b1_ev),
        ("H3", "H4", s_train, s_ev),
    ):
        h_train = raw_window_probability(base_train, train_w, factors)
        h_ev = raw_window_probability(base_ev, ev, factors)
        raw_scores[raw] = (h_train, h_ev)
        edges, prob = fit_binning(h_train, y_train, prior)
        preds[raw] = h_ev
        preds[calibrated] = apply_binning(h_ev, edges, prob)
    if with_ml:
        h3_train, h3_ev = raw_scores["H3"]
        x_train = window_feature_frame(train_w, regime, label, p0_day, h3_train)
        x_ev = window_feature_frame(ev, regime, label, p0_day, h3_ev)
        preds[ML_MODEL] = fit_predict("M1", x_train, train_w[label], x_ev)
        if indicator is not None:
            levels = sorted(windows[indicator].unique())
            preds[INDICATOR_MODEL] = fit_predict(
                "M1",
                with_indicators(x_train, train_w[indicator], levels),
                train_w[label],
                with_indicators(x_ev, ev[indicator], levels),
            )
    info = {
        "mes": month.isoformat(),
        "janelas_treino": len(train_w),
        "janelas": len(ev),
        "positivas": int(ev[label].to_numpy(np.float64).sum()),
        "prevalencia_dia_treino": p0_day,
    }
    return MonthPrediction(ev, preds, info)


def score_predictions(
    y: FloatArray, preds: Mapping[str, FloatArray], groups: npt.NDArray[Any], reps: int
) -> dict[str, Any]:
    """Métricas de cada modelo no conjunto avaliado; B0 é a referência do Brier skill."""
    ref = preds["B0"]
    return {m: _pooled(y, p, groups, ref, reps) for m, p in preds.items()}


def evaluate_horizons(
    panel: pd.DataFrame,
    months: tuple[date, ...] = VALIDATION_MONTHS,
    bootstrap_reps: int = BOOTSTRAP_REPS,
    allow_holdout: bool = False,
    with_ml: bool = False,
) -> dict[str, Any]:
    """B0 e H1–H4 (e J1, com `with_ml`) por horizonte, regime e rótulo, mês a mês."""
    check_months(months, allow_holdout)
    models = (*MODELS, ML_MODEL) if with_ml else MODELS
    panel_start = pd.to_datetime(panel["dia"]).min().date()
    out: dict[str, Any] = {"meses": [m.isoformat() for m in months], "resultados": {}}
    for horizon in HORIZONS:
        windows = window_table(panel, horizon)
        for regime in REGIMES:
            # Dias do histórico por mês do ano, lidos no 1º dia de cada janela.
            starts = windows.get("ativo_desde", panel_start)
            month_days = history_month_days(windows["inicio"], regime, starts)
            for label in LABELS:
                runs = [
                    predict_month(
                        panel,
                        windows,
                        month_days,
                        month,
                        regime,
                        label,
                        allow_holdout=allow_holdout,
                        with_ml=with_ml,
                    )
                    for month in months
                ]
                y_all = np.concatenate([r.windows[label].to_numpy(np.float64) for r in runs])
                g_all = np.concatenate([r.windows["inicio"].astype(str).to_numpy() for r in runs])
                preds = {m: np.concatenate([r.preds[m] for r in runs]) for m in models}
                pooled = score_predictions(y_all, preds, g_all, bootstrap_reps)
                entry: dict[str, Any] = {"por_mes": [r.info for r in runs], "validacao": pooled}
                if with_ml:
                    entry["J1_vs_H4"] = compare_ml(
                        y_all, preds[ML_MODEL], preds["H4"], g_all, bootstrap_reps
                    )
                out["resultados"][f"{horizon}/{regime}/{label}"] = entry
                logger.info(
                    "horizons.done %s/%s/%s %s",
                    horizon,
                    regime,
                    label,
                    " ".join(
                        f"{m}:bss={pooled[m]['brier_skill_vs_B0']:.3f},ece={pooled[m]['ece']:.4f}"
                        for m in models
                    ),
                )
    return out
