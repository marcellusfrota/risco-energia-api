"""Visão do estado."""

from luzometro_api.application.ports import SnapshotReader
from luzometro_api.application.snapshot import Versioned
from luzometro_api.domain.state import StateOverview


class GetState:
    def __init__(self, reader: SnapshotReader) -> None:
        self._reader = reader

    def execute(self) -> Versioned[StateOverview]:
        snapshot = self._reader.read()
        return Versioned(snapshot.state, snapshot.version)
