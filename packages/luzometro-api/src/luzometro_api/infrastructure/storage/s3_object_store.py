"""Adaptador de `ObjectStore` no Amazon S3 (boto3). Os erros do SDK passam por `s3_errors`."""

import logging
from typing import Any, Protocol

from botocore.exceptions import BotoCoreError, ClientError

from luzometro_api.application.publishing import StoredObject
from luzometro_api.domain.errors import StoredObjectNotFoundError
from luzometro_api.infrastructure.storage.s3_errors import (
    NOT_FOUND,
    NOT_MODIFIED,
    error_code,
    unavailable,
)

logger = logging.getLogger(__name__)


class S3Client(Protocol):
    """A parte do cliente S3 do boto3 que o adaptador usa."""

    def get_object(self, **params: Any) -> dict[str, Any]: ...

    def put_object(self, **params: Any) -> dict[str, Any]: ...

    def list_objects_v2(self, **params: Any) -> dict[str, Any]: ...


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
            code = error_code(exc)
            if code in NOT_MODIFIED:
                return None
            if code in NOT_FOUND:
                raise StoredObjectNotFoundError(f"{key} não está no bucket.") from exc
            raise unavailable(exc, "leitura", key) from exc
        except BotoCoreError as exc:
            raise unavailable(exc, "leitura", key) from exc
        return StoredObject(bytes(content), str(response["ETag"]))

    def put(self, key: str, content: bytes, content_type: str) -> None:
        try:
            self._client.put_object(
                Bucket=self._bucket, Key=key, Body=content, ContentType=content_type
            )
        except (ClientError, BotoCoreError) as exc:
            raise unavailable(exc, "envio", key) from exc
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
            raise unavailable(exc, "listagem", prefix) from exc
