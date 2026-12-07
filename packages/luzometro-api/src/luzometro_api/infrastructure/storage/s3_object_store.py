"""Adaptador de `ObjectStore` no Amazon S3 (boto3). Erros do SDK viram erros do domínio com o
código do S3 na mensagem; credenciais e conteúdo nunca vão para o log."""

import logging
from typing import Any, Protocol

from botocore.exceptions import BotoCoreError, ClientError, NoCredentialsError

from luzometro_api.application.publishing import StoredObject
from luzometro_api.domain.errors import StorageUnavailableError, StoredObjectNotFoundError

logger = logging.getLogger(__name__)

_NOT_MODIFIED = {"304", "NotModified"}
_NOT_FOUND = {"404", "NoSuchKey", "NotFound"}
NO_CREDENTIALS = (
    "Não achei credenciais da AWS. Configure o perfil (por exemplo, "
    "AWS_PROFILE=luzometro-publicador)."
)


class S3Client(Protocol):
    """A parte do cliente S3 do boto3 que o adaptador usa."""

    def get_object(self, **params: Any) -> dict[str, Any]: ...

    def put_object(self, **params: Any) -> dict[str, Any]: ...

    def list_objects_v2(self, **params: Any) -> dict[str, Any]: ...


def _error_code(exc: ClientError) -> str:
    response = exc.response
    if response.get("ResponseMetadata", {}).get("HTTPStatusCode") == 304:
        return "304"
    return str(response.get("Error", {}).get("Code", ""))


def _unavailable(exc: Exception, action: str, key: str) -> StorageUnavailableError:
    if isinstance(exc, NoCredentialsError):
        return StorageUnavailableError(NO_CREDENTIALS)
    detail = _error_code(exc) if isinstance(exc, ClientError) else type(exc).__name__
    logger.warning("storage.failed action=%s key=%s detail=%s", action, key, detail)
    return StorageUnavailableError(f"O S3 não atendeu ({action} de {key}): {detail}.")


class S3ObjectStore:
    def __init__(self, client: S3Client, bucket: str) -> None:
        self._client = client
        self._bucket = bucket

    def fetch(self, key: str, etag: str | None = None) -> StoredObject | None:
        params: dict[str, Any] = {"Bucket": self._bucket, "Key": key}
        if etag is not None:
            params["IfNoneMatch"] = etag
        try:
            response = self._client.get_object(**params)
            body = response["Body"]
            try:
                content = body.read()
            finally:
                body.close()
        except ClientError as exc:
            code = _error_code(exc)
            if code in _NOT_MODIFIED:
                return None
            if code in _NOT_FOUND:
                raise StoredObjectNotFoundError(f"{key} não está no bucket.") from exc
            raise _unavailable(exc, "leitura", key) from exc
        except BotoCoreError as exc:
            raise _unavailable(exc, "leitura", key) from exc
        return StoredObject(bytes(content), str(response["ETag"]))

    def put(self, key: str, content: bytes, content_type: str) -> None:
        try:
            self._client.put_object(
                Bucket=self._bucket, Key=key, Body=content, ContentType=content_type
            )
        except (ClientError, BotoCoreError) as exc:
            raise _unavailable(exc, "envio", key) from exc
        logger.info("storage.put key=%s bytes=%d", key, len(content))

    def list_keys(self, prefix: str) -> set[str]:
        keys: set[str] = set()
        params: dict[str, Any] = {"Bucket": self._bucket, "Prefix": prefix}
        try:
            while True:
                page = self._client.list_objects_v2(**params)
                keys.update(str(item["Key"]) for item in page.get("Contents", []))
                if not page.get("IsTruncated"):
                    return keys
                params["ContinuationToken"] = page["NextContinuationToken"]
        except (ClientError, BotoCoreError) as exc:
            raise _unavailable(exc, "listagem", prefix) from exc
