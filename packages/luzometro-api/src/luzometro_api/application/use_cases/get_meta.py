"""Metadados de um estado: datas, calibração, cobertura, causas, quadra e aviso."""

from luzometro_api.application.ports import StateReaders
from luzometro_api.application.snapshot import Versioned
from luzometro_api.application.state_snapshot import read_state
from luzometro_api.domain.meta import Meta


class GetMeta:
    def __init__(self, readers: StateReaders) -> None:
        self._readers = readers

    def execute(self, state: str) -> Versioned[Meta]:
        snapshot = read_state(self._readers, state)
        return Versioned(snapshot.meta, snapshot.version)
