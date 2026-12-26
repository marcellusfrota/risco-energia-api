"""Conjunto de arquivos da rotina na nuvem (D-066): o índice, os endereços no bucket e a porta do
armazenamento.

O índice diz qual versão de cada arquivo vale e é gravado por último: um envio interrompido
deixa o conjunto anterior inteiro, porque o bucket guarda as versões antigas por 30 dias.
"""

import hashlib
import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path, PurePosixPath
from typing import Protocol

from luzometro_api.domain.errors import BundleIntegrityError

INDEX_KEY = "rotina/conjunto.json"
FILES_PREFIX = "rotina/arquivos/"
INDEX_SCHEMA = 1


@dataclass(frozen=True)
class BundleEntry:
    path: str  # relativo à raiz, com `/`
    group: str
    sha256: str
    size: int
    version_id: str


@dataclass(frozen=True)
class TransferResult:
    changed: int  # arquivos transferidos
    unchanged: int  # arquivos que já eram iguais
    size: int  # bytes transferidos


class BundleStore(Protocol):
    def read_index(self) -> tuple[BundleEntry, ...]:
        """O índice atual; vazio se nada foi enviado ainda.

        Raises:
            StorageUnavailableError: o armazenamento não respondeu ou recusou o pedido.
            BundleIntegrityError: o índice não é legível.
        """
        ...

    def write_index(self, entries: Sequence[BundleEntry]) -> None:
        """Raises: StorageUnavailableError."""
        ...

    def upload(self, source: Path, key: str) -> str:
        """Envia o arquivo e devolve o identificador da versão. Raises: StorageUnavailableError."""
        ...

    def download(self, key: str, version_id: str, target: Path) -> None:
        """Grava essa versão em `target`.

        Raises:
            StoredObjectNotFoundError: a versão não existe mais.
            StorageUnavailableError: o armazenamento não respondeu ou recusou o pedido.
        """
        ...


def file_key(path: str) -> str:
    return FILES_PREFIX + path


def sha256_of(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def resolve_inside(root: Path, path: str) -> Path:
    """O arquivo `path` dentro de `root`. Raises: BundleIntegrityError se ele sair de `root`."""
    parts = PurePosixPath(path).parts
    if not parts or parts[0] == "/" or ".." in parts or "\\" in path or ":" in path:
        raise BundleIntegrityError(f"Caminho fora da pasta da rotina: {path!r}.")
    return root.joinpath(*parts)


def index_to_json(entries: Sequence[BundleEntry]) -> bytes:
    payload = {"versao_esquema": INDEX_SCHEMA, "arquivos": [asdict(e) for e in entries]}
    return json.dumps(payload, ensure_ascii=False, indent=1).encode("utf-8")


def index_from_json(content: bytes) -> tuple[BundleEntry, ...]:
    """Raises: BundleIntegrityError se o índice não tem o formato esperado."""
    try:
        payload = json.loads(content)
        if payload["versao_esquema"] != INDEX_SCHEMA:
            raise ValueError(f"esquema {payload['versao_esquema']}")
        return tuple(BundleEntry(**entry) for entry in payload["arquivos"])
    except (ValueError, KeyError, TypeError) as exc:
        raise BundleIntegrityError(f"Índice da rotina ilegível: {exc}.") from exc
