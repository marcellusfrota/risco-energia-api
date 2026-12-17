"""Casos de uso por estado (D-054), com portas falsas."""

from datetime import date

import pytest

from luzometro_api.application.snapshot import Snapshot
from luzometro_api.application.use_cases.list_state_municipalities import ListStateMunicipalities
from luzometro_api.application.use_cases.list_states import ListStates
from luzometro_api.domain.errors import UnknownStateError
from luzometro_api.domain.without_sheet import MunicipalityWithoutSheet
from luzometro_fakes import FakeReader


def test_states_with_a_valid_file_are_listed(snapshot: Snapshot, sp_snapshot: Snapshot) -> None:
    both = ListStates({"ce": FakeReader(snapshot), "sp": FakeReader(sp_snapshot)}).execute()
    assert [
        (s.code, s.abbreviation, s.name, s.municipality_count, s.data_until) for s in both.value
    ] == [
        ("ce", "CE", "Ceará", 2, date(2026, 9, 30)),
        ("sp", "SP", "São Paulo", 2, date(2026, 10, 31)),
    ]
    only_ce = ListStates({"ce": FakeReader(snapshot), "sp": FakeReader(None)}).execute()
    assert [s.code for s in only_ce.value] == ["ce"]
    assert only_ce.version != both.version


def test_state_cities_with_and_without_sheet_in_alphabetical_order(sp_snapshot: Snapshot) -> None:
    result = ListStateMunicipalities({"sp": FakeReader(sp_snapshot)}).execute("sp")
    names = [c.name for c in result.value]
    assert names == ["Guarulhos", "Holambra", "Mogi das Cruzes", "São Paulo"]
    assert result.version == "s1"
    assert isinstance(result.value[0], MunicipalityWithoutSheet)


def test_unknown_state_in_the_city_list() -> None:
    with pytest.raises(UnknownStateError):
        ListStateMunicipalities({}).execute("rj")
