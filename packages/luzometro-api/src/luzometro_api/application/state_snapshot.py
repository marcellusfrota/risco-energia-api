"""Instantâneo de um estado, pela sigla (D-054)."""

from luzometro_api.application.ports import StateReaders
from luzometro_api.application.snapshot import Snapshot
from luzometro_api.domain.errors import UnknownStateError


def read_state(readers: StateReaders, state: str) -> Snapshot:
    """Raises: UnknownStateError (sigla fora do produto) ou SnapshotUnavailableError."""
    reader = readers.get(state)
    if reader is None:
        raise UnknownStateError()
    return reader.read()
