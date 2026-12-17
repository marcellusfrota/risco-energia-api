"""Estados com dados agora (D-054): só entra o estado cujo arquivo passou na validação."""

import hashlib
from dataclasses import dataclass
from datetime import date

from luzometro_api.application.ports import StateReaders
from luzometro_api.application.snapshot import Versioned
from luzometro_api.domain.errors import SnapshotUnavailableError


@dataclass(frozen=True)
class StateSummary:
    code: str
    abbreviation: str
    name: str
    municipality_count: int  # cidades com ficha
    data_until: date


class ListStates:
    def __init__(self, readers: StateReaders) -> None:
        self._readers = readers

    def execute(self) -> Versioned[tuple[StateSummary, ...]]:
        found: list[StateSummary] = []
        versions: list[str] = []
        for reader in self._readers.values():
            try:
                snapshot = reader.read()
            except SnapshotUnavailableError:
                continue
            meta = snapshot.meta
            found.append(
                StateSummary(
                    meta.state.code,
                    meta.state.abbreviation,
                    meta.state.name,
                    meta.coverage.municipalities,
                    meta.forecast.data_until,
                )
            )
            versions.append(f"{meta.state.code}:{snapshot.version}")
        # A lista muda quando um estado entra, sai ou troca de versão.
        version = hashlib.sha256("|".join(versions).encode()).hexdigest()
        return Versioned(tuple(found), version)
