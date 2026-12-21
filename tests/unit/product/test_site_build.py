"""Chances do CE na montagem do site: o ajuste guardado é reaproveitado e a trava continua."""

from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from risco_energia_ce.modeling.protocol import HoldoutLockedError
from risco_energia_ce.product import site_build
from risco_energia_ce.product.forecast import forecast_live
from risco_energia_ce.product.live_fit import LiveFit
from risco_energia_ce.product.site_build import ce_forecasts
from tests.unit.product.test_forecast import PJ

STARTS = {"semana": date(2026, 9, 7), "mes": date(2026, 9, 1)}
UNTIL, TRAIN = date(2026, 8, 23), date(2026, 8, 24)  # treino depois do holdout: só liberado


def _panel(tmp_path: Path) -> Path:
    path = tmp_path / "painel.parquet"
    PJ.to_parquet(path, index=False)
    return path


def _boom(*args: object, **kwargs: object) -> LiveFit:
    raise AssertionError("treinou de novo")


def test_ce_forecasts_reuse_the_saved_fit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path, fits = _panel(tmp_path), tmp_path / "modelos"
    first = ce_forecasts(PJ, path, STARTS, UNTIL, TRAIN, True, fits)
    assert (fits / "semana" / "ajuste.json").exists() and (fits / "mes" / "ajuste.json").exists()
    for h in ("semana", "mes"):  # cada horizonte com o seu ajuste e a sua janela
        want = forecast_live(PJ, h, STARTS[h], UNTIL, TRAIN, allow_holdout=True, model="J1")
        pd.testing.assert_frame_equal(first[h], want, check_exact=True)
    monkeypatch.setattr(site_build, "fit_live", _boom)
    again = ce_forecasts(PJ, path, STARTS, UNTIL, TRAIN, True, fits)
    for h in ("semana", "mes"):
        pd.testing.assert_frame_equal(first[h], again[h], check_exact=True)


def test_ce_forecasts_keep_the_holdout_lock_with_a_saved_fit(tmp_path: Path) -> None:
    path, fits = _panel(tmp_path), tmp_path / "modelos"
    ce_forecasts(PJ, path, STARTS, UNTIL, TRAIN, True, fits)
    with pytest.raises(HoldoutLockedError):
        ce_forecasts(PJ, path, STARTS, UNTIL, TRAIN, False, fits)
