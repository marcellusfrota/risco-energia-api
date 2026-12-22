"""Instantâneo de um estado, pela sigla (D-054)."""

from luzometro_api.application.ports import StateReaders
from luzometro_api.application.snapshot import Snapshot
from luzometro_api.domain.distributor_page import DistributorPage
from luzometro_api.domain.errors import DistributorPagesUnavailableError, UnknownStateError


def read_state(readers: StateReaders, state: str) -> Snapshot:
    """Raises: UnknownStateError (sigla fora do produto) ou SnapshotUnavailableError."""
    reader = readers.get(state)
    if reader is None:
        raise UnknownStateError()
    return reader.read()


def require_distributor_pages(snapshot: Snapshot) -> tuple[DistributorPage, ...]:
    """Raises: DistributorPagesUnavailableError (arquivo no esquema 2, sem as páginas)."""
    if snapshot.distributor_pages is None:
        raise DistributorPagesUnavailableError()
    return snapshot.distributor_pages
