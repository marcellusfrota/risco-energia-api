"""Estado do serviço, para monitoramento: responde mesmo sem dados, com a situação do arquivo de
cada estado (D-054)."""

from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal

from luzometro_api.application.ports import SnapshotReader, StateReaders
from luzometro_api.domain.errors import SnapshotUnavailableError


@dataclass(frozen=True)
class StateHealth:
    state: str
    status: Literal["ok", "unavailable"]
    version: str | None
    generated_at: datetime | None
    data_until: date | None


@dataclass(frozen=True)
class Health:
    status: Literal["ok", "degraded", "unavailable"]  # degraded: algum estado sem dados
    states: tuple[StateHealth, ...]


def _check(state: str, reader: SnapshotReader) -> StateHealth:
    try:
        snapshot = reader.read()
    except SnapshotUnavailableError:
        return StateHealth(state, "unavailable", None, None, None)
    return StateHealth(
        state, "ok", snapshot.version, snapshot.generated_at, snapshot.meta.forecast.data_until
    )


class GetHealth:
    def __init__(self, readers: StateReaders) -> None:
        self._readers = readers

    def execute(self) -> Health:
        states = tuple(_check(state, reader) for state, reader in self._readers.items())
        ok = sum(s.status == "ok" for s in states)
        if states and ok == len(states):
            return Health("ok", states)
        return Health("degraded" if ok else "unavailable", states)
