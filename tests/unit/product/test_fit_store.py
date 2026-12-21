"""Ajuste guardado: mesma previsão; um cache com problema vira treino novo, sem parar nada."""

import json
import logging
from collections.abc import Callable
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from risco_energia_ce.product.fit_store import (
    BOOSTER_FILE,
    FIT_FILE,
    cached_forecast,
    load_fit,
    save_fit,
)
from risco_energia_ce.product.forecast import fit_live, predict_live
from risco_energia_ce.product.live_fit import FitMismatchError, LiveFit
from risco_energia_ce.product.region_forecast import region_fit_live, region_predict_live
from tests.unit.product.test_forecast import PJ, P
from tests.unit.product.test_region_forecast import LAST, _write

LOGGER = "risco_energia_ce.product.fit_store"
WEEK, UNTIL, TRAIN = date(2026, 9, 7), date(2026, 8, 23), date(2026, 8, 24)


def _ce_fit(model: str) -> LiveFit:
    return fit_live(PJ if model == "J1" else P, "semana", TRAIN, allow_holdout=True, model=model)


def _ce_predict(fit: LiveFit) -> pd.DataFrame:
    return predict_live(fit, PJ if fit.model == "J1" else P, "semana", WEEK, UNTIL)


def _counting(fit: Callable[[], LiveFit]) -> tuple[list[int], Callable[[], LiveFit]]:
    calls: list[int] = []

    def train() -> LiveFit:
        calls.append(1)
        return fit()

    return calls, train


@pytest.mark.parametrize("model", ["H4", "J1"])
def test_saved_ce_fit_predicts_exactly_like_the_fresh_one(tmp_path: Path, model: str) -> None:
    fit = _ce_fit(model)
    assert save_fit(tmp_path, "k", fit) > 0
    loaded = load_fit(tmp_path, "k")
    assert loaded is not None and loaded.model == model
    pd.testing.assert_frame_equal(_ce_predict(fit), _ce_predict(loaded), check_exact=True)
    assert (tmp_path / BOOSTER_FILE).exists() == (model == "J1")
    if model == "J1":
        assert (tmp_path / BOOSTER_FILE).read_bytes().startswith(b"tree")


def test_saved_sp_fit_predicts_exactly_like_the_fresh_one(tmp_path: Path) -> None:
    (tmp_path / "paineis").mkdir()
    panels, missing = _write(tmp_path / "paineis"), {"y": (date(2026, 1, 1),)}
    fit = region_fit_live(panels, "semana", LAST, missing)
    save_fit(tmp_path / "ajuste", "k", fit)
    loaded = load_fit(tmp_path / "ajuste", "k")
    assert loaded is not None and loaded.levels == ("x", "y")
    args = (panels, "semana", date(2026, 3, 31), LAST, missing)
    pd.testing.assert_frame_equal(
        region_predict_live(fit, *args), region_predict_live(loaded, *args), check_exact=True
    )


def test_h4_save_removes_an_old_booster(tmp_path: Path) -> None:
    save_fit(tmp_path, "k", _ce_fit("J1"))
    save_fit(tmp_path, "k", _ce_fit("H4"))
    loaded = load_fit(tmp_path, "k")
    assert not (tmp_path / BOOSTER_FILE).exists()
    assert loaded is not None and loaded.model == "H4" and loaded.booster is None


def test_load_fit_without_file_or_with_another_key_is_none(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger=LOGGER)
    assert load_fit(tmp_path / "nada", "k") is None
    assert any(
        r.levelno == logging.WARNING and "reason=ausente" in r.getMessage() for r in caplog.records
    )
    save_fit(tmp_path, "k", _ce_fit("H4"))
    assert load_fit(tmp_path, "j") is None
    assert "reason=chave_diferente" in caplog.text


def test_corrupt_files_mean_no_fit(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.WARNING, logger=LOGGER)
    fit = _ce_fit("J1")

    def truncated(d: Path) -> None:
        raw = (d / FIT_FILE).read_bytes()
        (d / FIT_FILE).write_bytes(raw[: len(raw) // 2])

    def flipped_model(d: Path) -> None:
        raw = bytearray((d / BOOSTER_FILE).read_bytes())
        raw[len(raw) // 2] ^= 1
        (d / BOOSTER_FILE).write_bytes(bytes(raw))

    def without_p0(d: Path) -> None:
        data = json.loads((d / FIT_FILE).read_text(encoding="utf-8"))
        del data["p0"]
        (d / FIT_FILE).write_text(json.dumps(data), encoding="utf-8")

    for name, damage in (("a", truncated), ("b", flipped_model), ("c", without_p0)):
        save_fit(tmp_path / name, "k", fit)
        damage(tmp_path / name)
        assert load_fit(tmp_path / name, "k") is None
    assert caplog.text.count("reason=corrompido") == 3


def test_cached_forecast_trains_once_then_reuses(tmp_path: Path) -> None:
    calls, train = _counting(lambda: _ce_fit("J1"))
    first = cached_forecast(tmp_path, "k", train, _ce_predict)
    again = cached_forecast(tmp_path, "k", train, _ce_predict)
    assert len(calls) == 1
    pd.testing.assert_frame_equal(first, again, check_exact=True)


def test_cached_forecast_retrains_when_the_saved_fit_does_not_fit(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.WARNING, logger=LOGGER)
    save_fit(tmp_path, "k", _ce_fit("H4"))  # guardado com a chave certa, mas não serve

    def predict(fit: LiveFit) -> pd.DataFrame:
        if fit.model != "J1":
            raise FitMismatchError("outro modelo")
        return _ce_predict(fit)

    calls, train = _counting(lambda: _ce_fit("J1"))
    out = cached_forecast(tmp_path, "k", train, predict)
    assert len(calls) == 1 and "reason=variaveis_diferentes" in caplog.text
    pd.testing.assert_frame_equal(out, _ce_predict(_ce_fit("J1")), check_exact=True)
    saved = load_fit(tmp_path, "k")
    assert saved is not None and saved.model == "J1"


def test_cached_forecast_survives_a_failed_save(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.WARNING, logger=LOGGER)
    not_a_dir = tmp_path / "arquivo"
    not_a_dir.write_text("não é uma pasta", encoding="utf-8")
    out = cached_forecast(not_a_dir, "k", lambda: _ce_fit("H4"), _ce_predict)
    assert len(out) == P["alimentador"].nunique()
    assert "fit_cache.save_failed" in caplog.text


def test_no_directory_means_no_cache(tmp_path: Path) -> None:
    calls, train = _counting(lambda: _ce_fit("H4"))
    cached_forecast(None, "k", train, _ce_predict)
    cached_forecast(None, "k", train, _ce_predict)
    assert len(calls) == 2 and not any(tmp_path.iterdir())


def test_edited_fit_json_is_corrupt(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    # JSON válido, mas alterado depois de gravado: número trocado ou campo com outro tipo.
    caplog.set_level(logging.WARNING, logger=LOGGER)
    for name, field, value in (("a", "p0", 0.5), ("b", "fatores", [])):
        folder = tmp_path / name
        save_fit(folder, "k", _ce_fit("H4"))
        data = json.loads((folder / FIT_FILE).read_text(encoding="utf-8"))
        data[field] = value
        (folder / FIT_FILE).write_text(json.dumps(data), encoding="utf-8")
        assert load_fit(folder, "k") is None
    assert caplog.text.count("reason=corrompido") == 2
