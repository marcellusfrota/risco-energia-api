"""Enviar ao bucket de dados o arquivo de publicação de um estado (D-040, D-054)."""

from dataclasses import dataclass
from datetime import datetime

from luzometro_api.application.publishing import (
    JSON_TYPE,
    ObjectStore,
    PublicationSource,
    publication_key,
)


@dataclass(frozen=True)
class PushedPublication:
    version: str
    generated_at: datetime
    size: int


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
