"""Página de uma distribuidora de um estado (D-056)."""

from luzometro_api.application.ports import StateReaders
from luzometro_api.application.snapshot import Versioned
from luzometro_api.application.state_snapshot import read_state, require_distributor_pages
from luzometro_api.domain.distributor_page import DistributorPage
from luzometro_api.domain.errors import DistributorNotFoundError


class GetDistributor:
    def __init__(self, readers: StateReaders) -> None:
        self._readers = readers

    def execute(self, state: str, code: str) -> Versioned[DistributorPage]:
        """Raises: UnknownStateError, SnapshotUnavailableError, DistributorPagesUnavailableError
        ou DistributorNotFoundError, nessa ordem."""
        snapshot = read_state(self._readers, state)
        require_distributor_pages(snapshot)
        page = snapshot.find_distributor_page(code)
        if page is None:
            raise DistributorNotFoundError()
        return Versioned(page, snapshot.version)
