"""Adaptador do S3 do conjunto da rotina, com o Stubber do botocore: os pedidos são conferidos
contra o modelo do S3 e nada sai da máquina."""

import io
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import boto3
import pytest
from botocore.response import StreamingBody
from botocore.stub import ANY, Stubber

from luzometro_api.application.bundle import INDEX_KEY, BundleEntry, index_to_json
from luzometro_api.domain.errors import (
    BundleIntegrityError,
    StorageUnavailableError,
    StoredObjectNotFoundError,
)
from luzometro_api.infrastructure.storage.s3_bundle_store import S3BundleStore

BUCKET = "luzometro-dados-teste"
KEY = "rotina/arquivos/data/a.parquet"
ENTRY = BundleEntry("data/a.parquet", "estado", "00", 3, "v1")


@pytest.fixture
def s3() -> Iterator[tuple[S3BundleStore, Stubber]]:
    client: Any = boto3.session.Session(
        aws_access_key_id="teste", aws_secret_access_key="teste", region_name="sa-east-1"
    ).client("s3")
    with Stubber(client) as stub:
        yield S3BundleStore(client, BUCKET), stub
        stub.assert_no_pending_responses()


def _body(content: bytes) -> StreamingBody:
    return StreamingBody(io.BytesIO(content), len(content))


def test_upload_streams_the_file_and_returns_the_version(
    s3: tuple[S3BundleStore, Stubber], tmp_path: Path
) -> None:
    store, stub = s3
    source = tmp_path / "a.parquet"
    source.write_bytes(b"abc")
    expected = {
        "Bucket": BUCKET,
        "Key": KEY,
        "Body": ANY,
        "ContentType": "application/octet-stream",
    }
    stub.add_response("put_object", {"VersionId": "v7"}, expected)
    assert store.upload(source, KEY) == "v7"


@pytest.mark.parametrize("response", [{}, {"VersionId": "null"}])
def test_upload_needs_a_versioned_bucket(
    s3: tuple[S3BundleStore, Stubber], tmp_path: Path, response: dict[str, str]
) -> None:
    store, stub = s3
    source = tmp_path / "a.parquet"
    source.write_bytes(b"abc")
    stub.add_response("put_object", response)
    with pytest.raises(StorageUnavailableError, match="versões"):
        store.upload(source, KEY)


def test_download_asks_for_the_exact_version(
    s3: tuple[S3BundleStore, Stubber], tmp_path: Path
) -> None:
    store, stub = s3
    params = {"Bucket": BUCKET, "Key": KEY, "VersionId": "v1"}
    stub.add_response("get_object", {"Body": _body(b"abc")}, params)
    store.download(KEY, "v1", tmp_path / "a.parquet")
    assert (tmp_path / "a.parquet").read_bytes() == b"abc"


@pytest.mark.parametrize(
    ("code", "status", "error"),
    [
        ("NoSuchVersion", 404, StoredObjectNotFoundError),
        ("NoSuchKey", 404, StoredObjectNotFoundError),
        ("AccessDenied", 403, StorageUnavailableError),
    ],
)
def test_download_errors_become_domain_errors(
    s3: tuple[S3BundleStore, Stubber],
    tmp_path: Path,
    code: str,
    status: int,
    error: type[Exception],
) -> None:
    store, stub = s3
    stub.add_client_error("get_object", code, http_status_code=status)
    with pytest.raises(error):
        store.download(KEY, "v1", tmp_path / "a.parquet")


def test_index_round_trip(s3: tuple[S3BundleStore, Stubber]) -> None:
    store, stub = s3
    content = index_to_json([ENTRY])
    params = {"Bucket": BUCKET, "Key": INDEX_KEY}
    stub.add_response(
        "put_object", {}, {**params, "Body": content, "ContentType": "application/json"}
    )
    stub.add_response("get_object", {"Body": _body(content), "ETag": "e"}, params)
    store.write_index([ENTRY])
    assert store.read_index() == (ENTRY,)


def test_missing_index_is_an_empty_bundle(s3: tuple[S3BundleStore, Stubber]) -> None:
    store, stub = s3
    stub.add_client_error("get_object", "NoSuchKey", http_status_code=404)
    assert store.read_index() == ()


@pytest.mark.parametrize(
    "content",
    [b"nada", b"[]", b'{"versao_esquema": 9, "arquivos": []}', b'{"versao_esquema": 1}'],
)
def test_broken_index_is_an_error(s3: tuple[S3BundleStore, Stubber], content: bytes) -> None:
    store, stub = s3
    stub.add_response("get_object", {"Body": _body(content), "ETag": "e"})
    with pytest.raises(BundleIntegrityError):
        store.read_index()
