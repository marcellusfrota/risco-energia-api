"""Adaptador de `BundleStore` no Amazon S3 (rotina na nuvem, D-066): arquivos em fluxo, sem
carregar o conteúdo na memória, e leitura por versão."""

import shutil
from collections.abc import Sequence
from pathlib import Path

from botocore.exceptions import BotoCoreError, ClientError

from luzometro_api.application.bundle import (
    INDEX_KEY,
    BundleEntry,
    index_from_json,
    index_to_json,
)
from luzometro_api.application.publishing import JSON_TYPE
from luzometro_api.domain.errors import StorageUnavailableError, StoredObjectNotFoundError
from luzometro_api.infrastructure.storage.s3_errors import NOT_FOUND, error_code, unavailable
from luzometro_api.infrastructure.storage.s3_object_store import S3Client, S3ObjectStore

FILE_TYPE = "application/octet-stream"
CHUNK_BYTES = 1024 * 1024
# Num bucket sem versões, o S3 não devolve o identificador ou devolve o texto "null".
UNVERSIONED = {None, "null"}


class S3BundleStore:
    def __init__(self, client: S3Client, bucket: str) -> None:
        self._client = client
        self._bucket = bucket
        self._objects = S3ObjectStore(client, bucket)

    def read_index(self) -> tuple[BundleEntry, ...]:
        try:
            stored = self._objects.fetch(INDEX_KEY)
        except StoredObjectNotFoundError:
            return ()
        return index_from_json(stored.content) if stored else ()

    def write_index(self, entries: Sequence[BundleEntry]) -> None:
        self._objects.put(INDEX_KEY, index_to_json(entries), JSON_TYPE)

    def upload(self, source: Path, key: str) -> str:
        try:
            with source.open("rb") as body:
                response = self._client.put_object(
                    Bucket=self._bucket, Key=key, Body=body, ContentType=FILE_TYPE
                )
        except (ClientError, BotoCoreError) as exc:
            raise unavailable(exc, "envio", key) from exc
        version = response.get("VersionId")
        if version in UNVERSIONED:
            raise StorageUnavailableError(
                "O bucket de dados não guarda versões; a rotina na nuvem precisa delas."
            )
        return str(version)

    def download(self, key: str, version_id: str, target: Path) -> None:
        try:
            response = self._client.get_object(Bucket=self._bucket, Key=key, VersionId=version_id)
            body = response["Body"]
            try:
                with target.open("wb") as file:
                    shutil.copyfileobj(body, file, CHUNK_BYTES)
            finally:
                body.close()
        except ClientError as exc:
            if error_code(exc) in NOT_FOUND:
                raise StoredObjectNotFoundError(
                    f"A versão guardada de {key} não está mais no bucket."
                ) from exc
            raise unavailable(exc, "leitura", key) from exc
        except BotoCoreError as exc:
            raise unavailable(exc, "leitura", key) from exc
