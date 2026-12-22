"""Páginas das distribuidoras no instantâneo: esquema 3, nomes das cidades e conferências."""

from collections.abc import Callable
from datetime import date
from typing import Any

import pytest

from luzometro_api.application.snapshot import Snapshot
from luzometro_api.domain.distributor_data import Criterion
from luzometro_api.domain.distributor_page import DistributorPage
from luzometro_api.infrastructure.publication.mapper import to_snapshot
from luzometro_api.infrastructure.publication.schema import PublicationFile
from luzometro_pages import with_pages


def _snapshot(doc: dict[str, Any]) -> Snapshot:
    return to_snapshot(PublicationFile.model_validate(doc), "s3")


def _page(snap: Snapshot, code: str) -> DistributorPage:
    page = snap.find_distributor_page(code)
    assert page is not None
    return page


def test_schema_3_pages_follow_the_catalog_with_city_names(sp_payload: dict[str, Any]) -> None:
    snap = _snapshot(with_pages(sp_payload))
    assert snap.distributor_pages is not None
    assert [p.code for p in snap.distributor_pages] == ["enel_sp", "edp_sp"]
    enel = _page(snap, "enel_sp")
    assert enel.name == "Enel SP"
    assert [c.name for c in enel.cities.with_sheet] == ["Mogi das Cruzes", "São Paulo"]
    assert enel.cities.with_sheet[0].divided and enel.cities.with_sheet[0].band == "near"
    assert enel.cities.without_sheet == ()
    edp = _page(snap, "edp_sp")
    assert [(c.name, c.reason) for c in edp.cities.without_sheet] == [
        ("Guarulhos", "incomplete_data")
    ]
    assert edp.series.recent is not None and edp.series.recent.months_out == (9,)
    assert edp.series.years[1].hours is None and edp.series.years[1].exclusions is None
    assert edp.data_quality.missing_months == (date(2022, 9, 1),)
    assert edp.model.week.criteria[0] == Criterion("brier_skill", 0.2, 0.0, True)
    assert edp.header.municipalities_with_sheet == 1 and edp.header.divided_municipalities == 1
    assert snap.find_distributor_page("enel_rj") is None


def test_schema_2_has_no_pages(payload: dict[str, Any]) -> None:
    assert to_snapshot(PublicationFile.model_validate(payload), "v1").distributor_pages is None


def test_schema_2_ignores_a_page_that_comes_anyway(payload: dict[str, Any]) -> None:
    doc = with_pages(payload)
    doc["versao_esquema"] = 2
    assert _snapshot(doc).distributor_pages is None


def test_hidden_line_keeps_the_name(sp_payload: dict[str, Any]) -> None:
    doc = with_pages(sp_payload)
    lines = doc["dados"]["distribuidoras"][1]["pagina"]["cidades"]["linhas"]
    lines[0] = {"codigo": "3530607", "dividida": True, "oculto": True}  # Mogi das Cruzes na EDP SP
    city = _page(_snapshot(doc), "edp_sp").cities.with_sheet[0]
    assert (city.name, city.hidden, city.hours, city.ratio, city.band) == (
        "Mogi das Cruzes",
        True,
        None,
        None,
        None,
    )


def test_schema_3_without_a_page_is_rejected(sp_payload: dict[str, Any]) -> None:
    doc = with_pages(sp_payload)
    del doc["dados"]["distribuidoras"][1]["pagina"]
    with pytest.raises(ValueError, match="edp_sp"):
        _snapshot(doc)


def _line(code: str) -> dict[str, Any]:
    return {"codigo": code, "dividida": False, "horas": 5.0, "razao": 1.0, "faixa": "perto"}


def _cities(doc: dict[str, Any], index: int) -> dict[str, Any]:
    cities: dict[str, Any] = doc["dados"]["distribuidoras"][index]["pagina"]["cidades"]
    return cities


BREAKS: list[Callable[[dict[str, Any]], object]] = [
    # São Paulo (só enel_sp) numa linha da EDP SP
    lambda d: _cities(d, 1)["linhas"].append(_line("3550308")),
    # Holambra (sem ficha, sem distribuidora) tratada como cidade com ficha
    lambda d: _cities(d, 1)["linhas"].append(_line("3519055")),
    # cidade com ficha listada como sem ficha
    lambda d: _cities(d, 0)["sem_ficha"].append(
        {"codigo": "3550308", "motivo": "dados_incompletos"}
    ),
]


@pytest.mark.parametrize("breaks", BREAKS)
def test_page_city_outside_the_distributor_is_rejected(
    sp_payload: dict[str, Any], breaks: Callable[[dict[str, Any]], object]
) -> None:
    doc = with_pages(sp_payload)
    breaks(doc)
    with pytest.raises(ValueError):
        _snapshot(doc)


def test_hidden_line_never_shows_numbers_even_if_the_file_has_them(
    sp_payload: dict[str, Any],
) -> None:
    doc = with_pages(sp_payload)
    _cities(doc, 1)["linhas"][0]["oculto"] = True  # Mogi das Cruzes, com horas, razão e faixa
    city = _page(_snapshot(doc), "edp_sp").cities.with_sheet[0]
    assert city.hidden and (city.hours, city.ratio, city.band) == (None, None, None)
