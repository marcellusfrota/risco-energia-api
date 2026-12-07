"""Enviar ao bucket de dados o arquivo de publicação da rotina diária (D-040)."""

from dataclasses import dataclass
from datetime import datetime

from luzometro_api.application.publishing import (
    JSON_TYPE,
    PUBLICATION_KEY,
    ObjectStore,
    PublicationSource,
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

    def execute(self) -> PushedPublication:
        """Raises: SnapshotUnavailableError (nada é enviado) ou StorageUnavailableError."""
        local = self._source.load()
        self._store.put(PUBLICATION_KEY, local.content, JSON_TYPE)
        snapshot = local.snapshot
        return PushedPublication(snapshot.version, snapshot.generated_at, len(local.content))
