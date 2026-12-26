"""Registro das chances de cada publicação: sem ele, não dá para medir o acerto depois."""

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from risco_energia_ce.errors import PublicationError
from risco_energia_ce.product import state_build
from risco_energia_ce.product.fit_key import code_version
from risco_energia_ce.product.forecast_record import forecast_record, write_forecast_record

NOW = datetime(2026, 12, 29, 9, 25, 12, tzinfo=UTC)
DATA: dict[str, Any] = {
    "uf": {"sigla": "CE"},
    "previsao": {
        "dados_ate": "2026-10-31",
        "semana_inicio": "2027-01-04",
        "mes_inicio": "2027-01-01",
    },
}


def _forecast(**chances: float) -> pd.DataFrame:
    return pd.DataFrame({"alimentador": list(chances), "probabilidade": list(chances.values())})


FORECASTS = {
    "semana": _forecast(A1=0.123456789, B2=0.5),
    "mes": _forecast(B2=0.75, A1=0.987654321),
}


def test_record_keeps_every_circuit_without_rounding() -> None:
    record = forecast_record(DATA, FORECASTS, NOW)
    assert record["circuitos"] == [
        {"alimentador": "A1", "semana": 0.123456789, "mes": 0.987654321},
        {"alimentador": "B2", "semana": 0.5, "mes": 0.75},
    ]


def test_record_says_what_it_belongs_to() -> None:
    record = forecast_record(DATA, FORECASTS, NOW)
    assert record["gerado_em"] == "2026-12-29T09:25:12+00:00"
    assert record["uf"] == "CE"
    assert {k: record[k] for k in DATA["previsao"]} == DATA["previsao"]
    assert record["codigo"] == code_version()


def test_a_circuit_missing_in_one_horizon_is_an_error() -> None:
    with pytest.raises(PublicationError, match="A1"):
        forecast_record(DATA, {**FORECASTS, "mes": _forecast(B2=0.75)}, NOW)


def test_a_repeated_circuit_is_an_error() -> None:
    twice = pd.concat([_forecast(A1=0.1, B2=0.5), _forecast(A1=0.9)])
    with pytest.raises(PublicationError, match="A1"):
        forecast_record(DATA, {**FORECASTS, "semana": twice}, NOW)


def test_circuits_are_sorted() -> None:
    forecasts = {h: _forecast(B2=0.5, A1=0.1) for h in ("semana", "mes")}
    record = forecast_record(DATA, forecasts, NOW)
    assert [c["alimentador"] for c in record["circuitos"]] == ["A1", "B2"]


def test_record_is_written_beside_the_publication(tmp_path: Path) -> None:
    path = write_forecast_record(forecast_record(DATA, FORECASTS, NOW), tmp_path)
    assert path == tmp_path / "previsoes" / "ce.json"
    assert json.loads(path.read_text(encoding="utf-8"))["circuitos"][0]["alimentador"] == "A1"
    assert [p.name for p in path.parent.iterdir()] == ["ce.json"]


def test_publication_and_record_share_the_moment_and_nothing_else(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(state_build, "check_state_data", lambda data, codes: None)
    path = state_build.publish_state(DATA, set(), tmp_path, NOW, FORECASTS)
    published = json.loads(path.read_text(encoding="utf-8"))
    record = json.loads((tmp_path / "previsoes" / "ce.json").read_text(encoding="utf-8"))
    assert published["gerado_em"] == record["gerado_em"]
    assert published["dados"] == DATA
