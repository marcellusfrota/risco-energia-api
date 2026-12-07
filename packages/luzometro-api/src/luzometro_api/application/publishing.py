"""Publicação no bucket de dados (D-040): a porta do armazenamento de objetos e o endereço de
cada arquivo. Quem envia (`luzometro-admin`) e quem lê (a API na Lambda) combinam por estas
chaves; o adaptador do S3 fica em `infrastructure/storage/`.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from luzometro_api.application.snapshot import Snapshot

PUBLICATION_KEY = "publicacao/luzometro.json"
DATABASE_KEY = "produtos/luzometro.db"
MEDIA_PREFIX = "produtos/midia/"
JSON_TYPE = "application/json"
DATABASE_TYPE = "application/octet-stream"

# Cópia consistente do banco dos produtos, pronta para enviar. Levanta
# ProductStoreUnavailableError se o banco não abre.
DatabaseExport = Callable[[], bytes]


@dataclass(frozen=True)
class StoredObject:
    content: bytes
    etag: str  # muda sempre que o conteúdo muda


class ObjectStore(Protocol):
    def fetch(self, key: str, etag: str | None = None) -> StoredObject | None:
        """O objeto, ou None se `etag` ainda é o do objeto guardado (nada mudou).

        Raises:
            StoredObjectNotFoundError: a chave não existe.
            StorageUnavailableError: o armazenamento não respondeu ou recusou o pedido.
        """
        ...

    def put(self, key: str, content: bytes, content_type: str) -> None:
        """Grava o objeto, substituindo o anterior.

        Raises:
            StorageUnavailableError: o armazenamento não respondeu ou recusou o pedido.
        """
        ...

    def list_keys(self, prefix: str) -> set[str]:
        """Todas as chaves que começam por `prefix`.

        Raises:
            StorageUnavailableError: o armazenamento não respondeu ou recusou o pedido.
        """
        ...


@dataclass(frozen=True)
class LocalPublication:
    """O arquivo de publicação gerado pela rotina diária, já validado."""

    content: bytes
    snapshot: Snapshot


class PublicationSource(Protocol):
    def load(self) -> LocalPublication:
        """Lê e valida o arquivo local.

        Raises:
            SnapshotUnavailableError: o arquivo não existe, não abre ou não passa na validação.
        """
        ...
