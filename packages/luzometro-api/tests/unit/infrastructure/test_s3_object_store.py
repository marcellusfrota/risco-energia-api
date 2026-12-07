"""Adaptador do S3: parâmetros e erros com um cliente falso, e os nomes dos parâmetros
conferidos contra o modelo do S3 pelo Stubber do botocore. Nada sai da máquina."""

import io
from pathlib import Path
from typing import Any

import boto3
import pytest
from botocore.exceptions import ClientError, EndpointConnectionError, NoCredentialsError
from botocore.response import StreamingBody
from botocore.stub import Stubber

from luzometro_api.application.publishing import StoredObject
from luzometro_api.domain.errors import StorageUnavailableError, StoredObjectNotFoundError
from luzometro_api.infrastructure.storage.s3_client import (
    ADMIN_TIMEOUTS,
    LAMBDA_TIMEOUTS,
    create_s3_client,
)
from luzometro_api.infrastructure.storage.s3_object_store import S3ObjectStore

BUCKET = "luzometro-dados-teste"
AWS_IDENTITY = ("AWS_PROFILE", "AWS_DEFAULT_PROFILE", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY")


@pytest.fixture(autouse=True)
def _isolated_aws_config(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Nada da configuração da AWS desta máquina entra nos testes, e nenhuma credencial é
    procurada na rede (serviço de metadados do EC2)."""
    for name in AWS_IDENTITY:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("AWS_CONFIG_FILE", str(tmp_path / "config"))
    monkeypatch.setenv("AWS_SHARED_CREDENTIALS_FILE", str(tmp_path / "credentials"))
    monkeypatch.setenv("AWS_EC2_METADATA_DISABLED", "true")


def _client_error(code: str, status: int) -> ClientError:
    response = {
        "Error": {"Code": code, "Message": "teste"},
        "ResponseMetadata": {"HTTPStatusCode": status},
    }
    return ClientError(response, "GetObject")


def _body(content: bytes) -> StreamingBody:
    return StreamingBody(io.BytesIO(content), len(content))


class RecordingClient:
    """Cliente falso: guarda os pedidos e devolve (ou levanta) as respostas na ordem dada."""

    def __init__(self, *answers: Any) -> None:
        self.answers = list(answers)
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def _answer(self, name: str, params: dict[str, Any]) -> dict[str, Any]:
        self.calls.append((name, params))
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    def get_object(self, **params: Any) -> dict[str, Any]:
        return self._answer("get_object", params)

    def put_object(self, **params: Any) -> dict[str, Any]:
        return self._answer("put_object", params)

    def list_objects_v2(self, **params: Any) -> dict[str, Any]:
        return self._answer("list_objects_v2", params)


def test_fetch_sends_the_etag_and_reads_the_body() -> None:
    client = RecordingClient({"Body": _body(b"dados"), "ETag": '"e2"'})
    assert S3ObjectStore(client, BUCKET).fetch("k", '"e1"') == StoredObject(b"dados", '"e2"')
    assert client.calls == [("get_object", {"Bucket": BUCKET, "Key": "k", "IfNoneMatch": '"e1"'})]


@pytest.mark.parametrize(("code", "status"), [("304", 304), ("NotModified", 304)])
def test_not_modified_is_none(code: str, status: int) -> None:
    client = RecordingClient(_client_error(code, status))
    assert S3ObjectStore(client, BUCKET).fetch("k", '"e1"') is None


def test_missing_key() -> None:
    client = RecordingClient(_client_error("NoSuchKey", 404))
    with pytest.raises(StoredObjectNotFoundError):
        S3ObjectStore(client, BUCKET).fetch("k")


@pytest.mark.parametrize(
    "error",
    [
        _client_error("AccessDenied", 403),
        EndpointConnectionError(endpoint_url="https://s3.example"),
    ],
)
def test_refusals_and_network_errors_become_storage_errors(error: Exception) -> None:
    with pytest.raises(StorageUnavailableError):
        S3ObjectStore(RecordingClient(error), BUCKET).fetch("k")


def test_missing_credentials_say_what_to_configure() -> None:
    store = S3ObjectStore(RecordingClient(NoCredentialsError()), BUCKET)
    with pytest.raises(StorageUnavailableError, match="AWS_PROFILE"):
        store.put("k", b"x", "text/plain")


def test_put_and_paginated_listing() -> None:
    client = RecordingClient(
        {},
        {
            "Contents": [{"Key": "produtos/midia/a.webp"}],
            "IsTruncated": True,
            "NextContinuationToken": "t",
        },
        {"Contents": [{"Key": "produtos/midia/b.webp"}], "IsTruncated": False},
    )
    store = S3ObjectStore(client, BUCKET)
    store.put("produtos/luzometro.db", b"db", "application/octet-stream")
    assert store.list_keys("produtos/midia/") == {"produtos/midia/a.webp", "produtos/midia/b.webp"}
    assert client.calls == [
        (
            "put_object",
            {
                "Bucket": BUCKET,
                "Key": "produtos/luzometro.db",
                "Body": b"db",
                "ContentType": "application/octet-stream",
            },
        ),
        ("list_objects_v2", {"Bucket": BUCKET, "Prefix": "produtos/midia/"}),
        (
            "list_objects_v2",
            {"Bucket": BUCKET, "Prefix": "produtos/midia/", "ContinuationToken": "t"},
        ),
    ]


def test_parameters_match_the_s3_model() -> None:
    """O cliente real valida nomes e tipos dos parâmetros; o Stubber responde antes da rede."""
    session = boto3.session.Session(
        aws_access_key_id="teste", aws_secret_access_key="teste", region_name="sa-east-1"
    )
    client = session.client("s3")
    store = S3ObjectStore(client, BUCKET)
    with Stubber(client) as stub:
        stub.add_response("get_object", {"Body": _body(b"x"), "ETag": '"e1"'})
        stub.add_client_error(
            "get_object",
            service_error_code="304",
            service_message="Not Modified",
            http_status_code=304,
        )
        stub.add_response("put_object", {"ETag": '"e2"'})
        stub.add_response(
            "list_objects_v2",
            {"Contents": [{"Key": "produtos/midia/a.webp"}], "IsTruncated": False},
        )
        assert store.fetch("k") == StoredObject(b"x", '"e1"')
        assert store.fetch("k", '"e1"') is None
        store.put("k", b"x", "application/json")
        assert store.list_keys("produtos/midia/") == {"produtos/midia/a.webp"}
        stub.assert_no_pending_responses()


def test_client_carries_the_timeouts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "teste")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "teste")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "sa-east-1")
    config = create_s3_client(LAMBDA_TIMEOUTS).meta.config  # type: ignore[attr-defined]
    assert (config.connect_timeout, config.read_timeout) == (1, 3)


def test_unknown_profile_is_a_storage_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AWS_PROFILE", "perfil-que-nao-existe")
    with pytest.raises(StorageUnavailableError, match="configuração da AWS"):
        create_s3_client(ADMIN_TIMEOUTS)
