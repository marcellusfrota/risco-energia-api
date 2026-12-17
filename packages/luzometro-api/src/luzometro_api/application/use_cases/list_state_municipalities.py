"""Todas as cidades de um estado, com e sem ficha, em ordem alfabética (D-054)."""

from luzometro_api.application.ports import StateReaders
from luzometro_api.application.snapshot import Versioned
from luzometro_api.application.state_snapshot import read_state
from luzometro_api.domain.municipality import Municipality, name_sort_key
from luzometro_api.domain.without_sheet import MunicipalityWithoutSheet

StateCity = Municipality | MunicipalityWithoutSheet


class ListStateMunicipalities:
    def __init__(self, readers: StateReaders) -> None:
        self._readers = readers

    def execute(self, state: str) -> Versioned[tuple[StateCity, ...]]:
        snapshot = read_state(self._readers, state)
        cities: list[StateCity] = [*snapshot.municipalities, *snapshot.without_sheet]
        cities.sort(key=lambda c: (name_sort_key(c.name), c.code))
        return Versioned(tuple(cities), snapshot.version)
