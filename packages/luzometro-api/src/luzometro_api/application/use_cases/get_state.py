"""Visão de um estado."""

from luzometro_api.application.ports import StateReaders
from luzometro_api.application.snapshot import Versioned
from luzometro_api.application.state_snapshot import read_state
from luzometro_api.domain.state import StateOverview


class GetState:
    def __init__(self, readers: StateReaders) -> None:
        self._readers = readers

    def execute(self, state: str) -> Versioned[StateOverview]:
        snapshot = read_state(self._readers, state)
        return Versioned(snapshot.state, snapshot.version)
