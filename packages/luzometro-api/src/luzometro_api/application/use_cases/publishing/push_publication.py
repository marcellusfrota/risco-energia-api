"""Enviar ao bucket de dados o arquivo de publicação de cada estado (D-040, D-054)."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime

from luzometro_api.application.publishing import (
    JSON_TYPE,
    ObjectStore,
    PublicationSource,
    publication_key,
)
from luzometro_api.domain.errors import SnapshotUnavailableError, StorageUnavailableError


@dataclass(frozen=True)
class PushedPublication:
    version: str
    generated_at: datetime
    size: int


@dataclass(frozen=True)
class PushResult:
    state: str
    pushed: PushedPublication | None
    error: str | None  # mensagem em pt-BR quando nada foi enviado


class PushPublication:
    def __init__(self, source: PublicationSource, store: ObjectStore) -> None:
        self._source = source
        self._store = store

    def execute(self, state: str) -> PushedPublication:
        """Raises: SnapshotUnavailableError (nada é enviado) ou StorageUnavailableError."""
        local = self._source.load(state)
        self._store.put(publication_key(state), local.content, JSON_TYPE)
        snapshot = local.snapshot
        return PushedPublication(snapshot.version, snapshot.generated_at, len(local.content))

    def execute_all(self, states: Iterable[str]) -> tuple[PushResult, ...]:
        """Cada estado sozinho: a falha de um não impede o envio dos outros (D-054)."""
        results: list[PushResult] = []
        for state in states:
            try:
                results.append(PushResult(state, self.execute(state), None))
            except (SnapshotUnavailableError, StorageUnavailableError) as exc:
                results.append(PushResult(state, None, exc.message))
        return tuple(results)
