"""Municípios com ficha de um estado, em ordem alfabética (busca e tabela)."""

from luzometro_api.application.ports import StateReaders
from luzometro_api.application.snapshot import Versioned
from luzometro_api.application.state_snapshot import read_state
from luzometro_api.domain.municipality import Municipality, name_sort_key


class ListMunicipalities:
    def __init__(self, readers: StateReaders) -> None:
        self._readers = readers

    def execute(self, state: str) -> Versioned[tuple[Municipality, ...]]:
        snapshot = read_state(self._readers, state)
        ordered = sorted(snapshot.municipalities, key=lambda m: (name_sort_key(m.name), m.code))
        return Versioned(tuple(ordered), snapshot.version)
