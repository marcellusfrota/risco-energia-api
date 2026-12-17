"""Arquivo de publicação → domínio: validação do contrato e conversão."""

import json
from datetime import date
from typing import Any

import pytest
from pydantic import ValidationError

from luzometro_api.domain.distributors import DistributorRef, Note
from luzometro_api.domain.states import StateInfo
from luzometro_api.infrastructure.publication.mapper import to_snapshot
from luzometro_api.infrastructure.publication.parse import parse_publication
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
    assert "com a distribuidora nem com a ANEEL" in meta.notice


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
        lambda p: p.update(versao_esquema=1),
        lambda p: p.update(gerado_em="2026-12-05T13:12:33"),  # sem fuso
        lambda p: p["dados"]["municipios"][0].update(meses=[0.1] * 11),
        lambda p: p["dados"]["municipios"][0].update(codigo="230440"),
        lambda p: p["dados"]["estado"].pop("uc"),
        lambda p: p["dados"].pop("uf"),
        lambda p: p["dados"]["ficha"].pop("meses_fora"),
        lambda p: p["dados"]["sem_ficha"][0].update(motivo="outro"),
        lambda p: p["dados"]["municipios"][0].update(distribuidoras=[]),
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


def test_state_distributors_and_sheet_months(payload: dict[str, Any]) -> None:
    snapshot = _snapshot(payload)
    meta = snapshot.meta

    assert meta.state == StateInfo("ce", "CE", "Ceará")
    assert [d.ref for d in meta.distributors] == [DistributorRef("enel_ce", "Enel CE")]
    assert (meta.sheet.months, meta.sheet.excluded_months, meta.sheet.excluded_label) == (
        12,
        (),
        None,
    )
    fortaleza = snapshot.find_municipality("2304400")
    assert fortaleza is not None
    assert fortaleza.state == "ce"
    assert fortaleza.distributors == (DistributorRef("enel_ce", "Enel CE"),)
    neighbor = snapshot.find_without_sheet("2300804")
    assert neighbor is not None and neighbor.reason == "served_by_neighbors"


def test_sao_paulo_file(sp_payload: dict[str, Any]) -> None:
    snapshot = _snapshot(sp_payload)

    assert snapshot.meta.season is None and snapshot.state.season is None
    assert "com as distribuidoras nem com a ANEEL" in snapshot.meta.notice
    assert snapshot.state.highlights.rainy_season_share is None
    assert snapshot.meta.sheet.excluded_months == (date(2026, 9, 1),)
    assert snapshot.meta.sheet.excluded_label == "setembro de 2026"
    edp = snapshot.meta.distributors[1]
    assert edp.notes.week == (Note("ece", 0.042, 0.03),)
    assert edp.notes.month == (Note("ece", 0.052, 0.05),)
    mogi = snapshot.find_municipality("3530607")
    assert mogi is not None and [d.code for d in mogi.distributors] == ["edp_sp", "enel_sp"]
    reasons = {m.code: (m.reason, m.distributors) for m in snapshot.without_sheet}
    assert reasons == {
        "3518800": ("incomplete_data", (DistributorRef("edp_sp", "EDP SP"),)),
        "3519055": ("no_records", ()),
    }


def _repeat_distributor(p: dict[str, Any]) -> None:
    p["dados"]["distribuidoras"].append(p["dados"]["distribuidoras"][0])


@pytest.mark.parametrize(
    ("breaks", "message"),
    [
        (lambda p: p["dados"]["uf"].update(sigla="RJ"), "fora do produto"),
        (lambda p: p["dados"]["municipios"][0].update(codigo="3550308"), "fora de CE"),
        (lambda p: p["dados"]["sem_ficha"][0].update(codigo="2304400"), "repetido"),
        (lambda p: p["dados"]["municipios"][0].update(distribuidoras=["enel_sp"]), "catálogo"),
        (_repeat_distributor, "repetida"),
    ],
)
def test_incoherent_file_is_rejected(payload: dict[str, Any], breaks: Any, message: str) -> None:
    breaks(payload)
    with pytest.raises(ValueError, match=message):
        _snapshot(payload)


def test_file_of_another_state_is_rejected(sp_payload: dict[str, Any]) -> None:
    raw = json.dumps(sp_payload).encode("utf-8")
    assert parse_publication(raw, "sp").meta.state.code == "sp"
    with pytest.raises(ValueError, match="traz os dados de sp"):
        parse_publication(raw, "ce")
