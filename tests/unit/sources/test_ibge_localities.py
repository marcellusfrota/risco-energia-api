"""Lista de municípios do IBGE: formato, prefixo da UF e registro (sem rede)."""

import json
from pathlib import Path

import httpx
import pytest

from risco_energia_ce.errors import CatalogFormatError
from risco_energia_ce.sources.http import make_client
from risco_energia_ce.sources.ibge_localities import (
    fetch_municipalities,
    load_municipalities,
    parse_municipalities,
    write_with_record,
)

PAYLOAD = [{"id": 3550308, "nome": "São Paulo"}, {"id": 3509502, "nome": "Campinas"}]


def test_parse_sorts_and_checks_prefix() -> None:
    assert parse_municipalities(PAYLOAD, "35") == [
        ("3509502", "Campinas"),
        ("3550308", "São Paulo"),
    ]
    with pytest.raises(CatalogFormatError):
        parse_municipalities(PAYLOAD, "23")
    with pytest.raises(CatalogFormatError):
        parse_municipalities({"id": 1}, "35")


def test_fetch_and_record(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/estados/35/municipios")
        return httpx.Response(200, json=PAYLOAD)

    with make_client(httpx.MockTransport(handler)) as client:
        result = fetch_municipalities(client, "35")
    path = tmp_path / "municipios_sp.json"
    record = write_with_record(result, path)

    assert record["arquivo"] == "municipios_sp.json"
    assert record["bytes"] == path.stat().st_size
    assert len(record["sha256"]) == 64
    saved = json.loads((tmp_path / "municipios_sp.json.registro.json").read_text("utf-8"))
    assert saved["url"].endswith("/estados/35/municipios")
    assert load_municipalities(path, "35")[1] == ("3550308", "São Paulo")
