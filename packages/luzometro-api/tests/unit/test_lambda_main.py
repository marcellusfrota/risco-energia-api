"""A API como roda na Lambda: Mangum, cópias do bucket num /tmp de teste e bucket em memória."""

import base64
import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from mangum import Mangum

from luzometro_api import lambda_main
from luzometro_api.application.publishing import (
    DATABASE_KEY,
    DATABASE_TYPE,
    JSON_TYPE,
    MEDIA_PREFIX,
    publication_key,
)
from luzometro_api.domain.images import photo_name
from luzometro_api.infrastructure.database.engine import create_database_engine
from luzometro_api.infrastructure.database.export import export_sqlite
from luzometro_api.infrastructure.database.migrate import upgrade_database
from luzometro_api.infrastructure.database.product_repository import SqlProductRepository
from luzometro_api.infrastructure.settings import Settings
from luzometro_db import sqlite_url
from luzometro_fakes import FRONT, NOBREAK, NOW, WEBP, InMemoryObjectStore, ManualClock

PHOTO = photo_name(WEBP)
DATA_CACHE = "public, max-age=300, stale-while-revalidate=60, stale-if-error=86400"


def _event(path: str) -> dict[str, Any]:
    """Pedido no formato 2.0 das function URLs, como o CloudFront o entrega à Lambda."""
    host = "exemplo.lambda-url.sa-east-1.on.aws"
    http = {
        "method": "GET",
        "path": path,
        "protocol": "HTTP/1.1",
        "sourceIp": "203.0.113.10",
        "userAgent": "teste",
    }
    return {
        "version": "2.0",
        "routeKey": "$default",
        "rawPath": path,
        "rawQueryString": "",
        "headers": {
            "host": host,
            "origin": FRONT,
            "x-forwarded-proto": "https",
            "x-forwarded-port": "443",
        },
        "requestContext": {
            "domainName": host,
            "http": http,
            "requestId": "teste",
            "routeKey": "$default",
            "stage": "$default",
        },
        "isBase64Encoded": False,
    }


def _get(adapter: Mangum, path: str) -> tuple[int, dict[str, str], bytes]:
    response = adapter(_event(path), None)  # type: ignore[arg-type]
    body = response.get("body") or ""
    content = base64.b64decode(body) if response.get("isBase64Encoded") else body.encode()
    headers = {k.lower(): v for k, v in (response.get("headers") or {}).items()}
    return response["statusCode"], headers, content


def _database(folder: Path) -> bytes:
    url = sqlite_url(folder / "luzometro.db")
    engine = create_database_engine(url)
    upgrade_database(engine)
    SqlProductRepository(engine).add(replace(NOBREAK, photo=PHOTO), NOW)
    engine.dispose()
    return export_sqlite(url)


@pytest.fixture
def bucket(
    tmp_path: Path, payload: dict[str, Any], sp_payload: dict[str, Any]
) -> InMemoryObjectStore:
    store = InMemoryObjectStore()
    store.put(publication_key("ce"), json.dumps(payload).encode("utf-8"), JSON_TYPE)
    store.put(publication_key("sp"), json.dumps(sp_payload).encode("utf-8"), JSON_TYPE)
    store.put(DATABASE_KEY, _database(tmp_path / "origem"), DATABASE_TYPE)
    store.put(MEDIA_PREFIX + PHOTO, WEBP, "image/webp")
    return store


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    tmp = tmp_path / "tmp-da-lambda"
    return Settings(  # type: ignore[call-arg]
        _env_file=None,
        publication_dir=tmp / "publicacao",
        database_url=sqlite_url(tmp / "banco" / "luzometro.db"),
        media_dir=tmp / "midia",
        cors_origins=(FRONT,),
    )


def _adapter(settings: Settings, bucket: InMemoryObjectStore, clock: ManualClock) -> Mangum:
    return Mangum(lambda_main.build_lambda_app(settings, bucket, clock), lifespan="off")


def _version(adapter: Mangum, state: str = "ce") -> str:
    states = json.loads(_get(adapter, "/v1/health")[2])["states"]
    return str(next(s["version"] for s in states if s["state"] == state))


def test_serves_data_showcase_and_photos_from_the_bucket(
    settings: Settings, bucket: InMemoryObjectStore
) -> None:
    adapter = _adapter(settings, bucket, ManualClock())
    status, headers, _ = _get(adapter, "/v1/meta")
    assert status == 200 and headers["cache-control"] == DATA_CACHE
    assert headers["access-control-allow-origin"] == FRONT
    status, _, body = _get(adapter, "/v1/showcase")
    assert status == 200 and json.loads(body)["products"][0]["title"] == "Nobreak 600 VA"
    status, headers, body = _get(adapter, f"/v1/showcase/photos/{PHOTO}")
    assert (status, body) == (200, WEBP)
    assert headers["cache-control"] == "public, max-age=31536000, immutable"


def test_checks_the_bucket_at_most_once_per_interval(
    settings: Settings, bucket: InMemoryObjectStore, payload: dict[str, Any]
) -> None:
    clock = ManualClock()
    adapter = _adapter(settings, bucket, clock)
    first = _version(adapter)
    # Outro tamanho de propósito: no Windows, duas gravações seguidas podem sair com a mesma
    # data de modificação, e o leitor só relê o arquivo quando tamanho ou data mudam.
    bucket.put(publication_key("ce"), json.dumps(payload, indent=1).encode("utf-8"), JSON_TYPE)
    assert [_version(adapter) for _ in range(3)] == [first] * 3
    assert sum(key == publication_key("ce") for key, _ in bucket.fetches) == 1
    clock.now = 60
    assert _version(adapter) != first


def test_without_copy_and_without_bucket_answers_503(
    settings: Settings, bucket: InMemoryObjectStore
) -> None:
    bucket.offline = True
    adapter = _adapter(settings, bucket, ManualClock())
    status, headers, body = _get(adapter, "/v1/meta")
    assert status == 503 and json.loads(body)["error"]["code"] == "data_unavailable"
    assert headers["cache-control"] == "no-store"
    status, _, body = _get(adapter, "/v1/showcase")
    assert status == 503 and json.loads(body)["error"]["code"] == "showcase_unavailable"


def test_keeps_serving_the_last_copy_when_the_bucket_fails(
    settings: Settings, bucket: InMemoryObjectStore
) -> None:
    clock = ManualClock()
    adapter = _adapter(settings, bucket, clock)
    assert _get(adapter, "/v1/meta")[0] == 200 and _get(adapter, "/v1/showcase")[0] == 200
    bucket.offline = True
    clock.now = 600
    assert _get(adapter, "/v1/meta")[0] == 200 and _get(adapter, "/v1/showcase")[0] == 200


def test_a_missing_state_file_only_takes_that_state(
    settings: Settings, bucket: InMemoryObjectStore
) -> None:
    del bucket.objects[publication_key("sp")]
    adapter = _adapter(settings, bucket, ManualClock())
    assert _get(adapter, "/v1/meta")[0] == 200
    status, _, body = _get(adapter, "/v1/municipalities/3550308")
    assert status == 503 and json.loads(body)["error"]["code"] == "data_unavailable"
    assert json.loads(_get(adapter, "/v1/health")[2])["status"] == "degraded"


def test_handler_requires_the_bucket(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)  # longe do .env de api/
    monkeypatch.delenv("LUZOMETRO_DATA_BUCKET", raising=False)
    lambda_main._adapter.cache_clear()
    with pytest.raises(RuntimeError, match="LUZOMETRO_DATA_BUCKET"):
        lambda_main.handler(_event("/v1/health"), None)  # type: ignore[arg-type]
    lambda_main._adapter.cache_clear()
