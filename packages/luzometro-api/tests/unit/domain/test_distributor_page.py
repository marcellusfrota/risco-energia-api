"""Página da distribuidora: ordem alfabética das cidades e resumo da listagem."""

from datetime import date

from luzometro_api.domain.distributor_data import DataQuality, HorizonModel, ModelCheck
from luzometro_api.domain.distributor_page import (
    DistributorCities,
    DistributorCity,
    DistributorHeader,
    DistributorPage,
    by_name,
    summary,
)
from luzometro_api.domain.distributor_series import DistributorCharacter, DistributorSeries


def _city(code: str, name: str) -> DistributorCity:
    return DistributorCity(
        code, name, divided=False, hidden=False, hours=5.0, ratio=1.0, band="near"
    )


def _page(header: DistributorHeader) -> DistributorPage:
    return DistributorPage(
        code="cpfl_paulista",
        name="CPFL Paulista",
        header=header,
        series=DistributorSeries(years=(), recent=None),
        character=DistributorCharacter("out/2025 a set/2026", None, None, None, None),
        cities=DistributorCities(mean_hours=None, with_sheet=(), without_sheet=()),
        data_quality=DataQuality(date(2026, 9, 30), None, None, None, (), (), None),
        model=ModelCheck(HorizonModel("J1D", ()), HorizonModel("J1D", ())),
    )


def test_cities_in_alphabetical_order_without_accents() -> None:
    cities = [
        _city("3555356", "Ubarana"),
        _city("3500600", "Águas de Lindóia"),
        _city("3501905", "Amparo"),
    ]
    assert [c.name for c in by_name(cities)] == ["Águas de Lindóia", "Amparo", "Ubarana"]


def test_same_name_falls_back_to_the_code() -> None:
    cities = [_city("3500002", "Bom Jesus"), _city("3500001", "Bom Jesus")]
    assert [c.code for c in by_name(cities)] == ["3500001", "3500002"]


def test_summary_comes_from_the_header() -> None:
    s = summary(_page(DistributorHeader(740, 4153928, 168, 16, 0)))
    assert (s.code, s.name) == ("cpfl_paulista", "CPFL Paulista")
    assert (s.customers, s.circuits) == (4153928, 740)
    assert (s.municipalities_with_sheet, s.municipalities_without_sheet) == (168, 16)
