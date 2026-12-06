"""Arquivo de publicação → domínio: validação do contrato e conversão."""

from datetime import date
from typing import Any

import pytest
from pydantic import ValidationError

from luzometro_api.infrastructure.publication.mapper import to_snapshot
from luzometro_api.infrastructure.publication.schema import PublicationFile


def _snapshot(payload: dict[str, Any]) -> Any:
    return to_snapshot(PublicationFile.model_validate(payload), "abc")


def test_meta_brings_dates_calibration_coverage_and_causes(payload: dict[str, Any]) -> None:
    meta = _snapshot(payload).meta

    assert meta.forecast.data_until == date(2026, 9, 30)
    assert meta.forecast.final_test is not None
    assert meta.forecast.final_test.month.observed == 0.73
    assert (meta.coverage.municipalities, meta.coverage.circuits) == (2, 3)
    assert meta.coverage.min_customers_per_circuit == 50
    assert (meta.causes[0].key, meta.causes[0].name) == ("Meio ambiente", "Natureza")
    assert meta.season is not None
    assert meta.season.scenarios[0].mechanisms[0].name == "raios"
    assert meta.notice.startswith("São estimativas")


def test_hidden_circuit_keeps_only_the_code(payload: dict[str, Any]) -> None:
    hidden = payload["dados"]["municipios"][0]["lista_circuitos"][1]
    hidden.update({"uc": 12, "horas": 99.0, "chance_semana": 0.9})  # mesmo que o arquivo traga

    circuit = _snapshot(payload).municipalities[0].circuits[1]

    assert circuit.hidden
    assert (circuit.customers, circuit.hours, circuit.chances.week) == (None, None, None)


def test_season_without_scenarios(payload: dict[str, Any]) -> None:
    snapshot = _snapshot(payload)

    abaiara = snapshot.find_municipality("2300101")
    assert abaiara is not None and abaiara.season is not None
    assert abaiara.season.scenarios is None


def test_old_files_with_the_showcase_are_still_valid(payload: dict[str, Any]) -> None:
    """Até a D-039, a vitrine vinha na publicação; agora vem do banco e a chave é ignorada."""
    payload["vitrine"] = {"produtos": [], "formulario": None}
    assert _snapshot(payload).find_municipality("2304400") is not None


def test_extra_fields_are_ignored(payload: dict[str, Any]) -> None:
    payload["dados"]["campo_novo"] = {"qualquer": 1}
    assert _snapshot(payload).version == "abc"


@pytest.mark.parametrize(
    "breaks",
    [
        lambda p: p.update(versao_esquema=2),
        lambda p: p.update(gerado_em="2026-12-05T13:12:33"),  # sem fuso
        lambda p: p["dados"]["municipios"][0].update(meses=[0.1] * 11),
        lambda p: p["dados"]["municipios"][0].update(codigo="230440"),
        lambda p: p["dados"]["estado"].pop("uc"),
    ],
)
def test_broken_contract_is_rejected(payload: dict[str, Any], breaks: Any) -> None:
    breaks(payload)
    with pytest.raises(ValidationError):
        PublicationFile.model_validate(payload)


def test_cause_names_and_texts_must_match(payload: dict[str, Any]) -> None:
    payload["dados"]["textos_causas"].pop()
    with pytest.raises(ValueError, match="tamanhos diferentes"):
        _snapshot(payload)
