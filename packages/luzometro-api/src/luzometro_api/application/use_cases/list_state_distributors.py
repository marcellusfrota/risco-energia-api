"""Distribuidoras de um estado, em ordem alfabética, sem números de desempenho (D-056)."""

from dataclasses import dataclass
from datetime import date

from luzometro_api.application.ports import StateReaders
from luzometro_api.application.snapshot import Versioned
from luzometro_api.application.state_snapshot import read_state, require_distributor_pages
from luzometro_api.domain.distributor_page import DistributorSummary, by_name, summary


@dataclass(frozen=True)
class DistributorList:
    data_until: date
    items: tuple[DistributorSummary, ...]


class ListStateDistributors:
    def __init__(self, readers: StateReaders) -> None:
        self._readers = readers

    def execute(self, state: str) -> Versioned[DistributorList]:
        snapshot = read_state(self._readers, state)
        pages = require_distributor_pages(snapshot)
        items = by_name(summary(page) for page in pages)
        listing = DistributorList(snapshot.meta.forecast.data_until, items)
        return Versioned(listing, snapshot.version)
