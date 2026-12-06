"""CORS: o front em outra origem (spec §5.4)."""

from collections.abc import Callable

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from luzometro_api.presentation.cors import install_cors
from luzometro_fakes import FRONT

OTHER = "https://site-qualquer.example"


def _preflight(client: TestClient, origin: str, method: str = "GET") -> object:
    return client.options(
        "/v1/state", headers={"Origin": origin, "Access-Control-Request-Method": method}
    )


def test_allowed_origin_gets_the_header(client: TestClient) -> None:
    r = client.get("/v1/state", headers={"Origin": FRONT})
    assert r.headers["access-control-allow-origin"] == FRONT
    assert "etag" in r.headers["access-control-expose-headers"].lower()
    assert "origin" in r.headers["vary"].lower()
    assert "access-control-allow-credentials" not in r.headers


def test_denied_origin_gets_nothing(client: TestClient) -> None:
    r = client.get("/v1/state", headers={"Origin": OTHER})
    assert r.status_code == 200  # o servidor responde; quem bloqueia é o navegador
    assert "access-control-allow-origin" not in r.headers


def test_allowed_preflight(client: TestClient) -> None:
    r = _preflight(client, FRONT)
    assert r.status_code == 200  # type: ignore[attr-defined]
    headers = r.headers  # type: ignore[attr-defined]
    assert headers["access-control-allow-origin"] == FRONT
    assert "GET" in headers["access-control-allow-methods"]
    assert headers["access-control-max-age"] == "600"


@pytest.mark.parametrize(("origin", "method"), [(OTHER, "GET"), (FRONT, "POST")])
def test_refused_preflight(client: TestClient, origin: str, method: str) -> None:
    r = _preflight(client, origin, method)
    assert r.status_code == 400  # type: ignore[attr-defined]
    if origin == OTHER:
        assert "access-control-allow-origin" not in r.headers  # type: ignore[attr-defined]


def test_without_origins_there_is_no_cors(make_client: Callable[..., TestClient]) -> None:
    r = make_client(origins=()).get("/v1/state", headers={"Origin": FRONT})
    assert "access-control-allow-origin" not in r.headers


def test_wildcard_is_refused_even_past_the_settings() -> None:
    with pytest.raises(ValueError, match="'\\*'"):
        install_cors(FastAPI(), ["*"])
