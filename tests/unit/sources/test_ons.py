"""Catálogo do ONS: seleção do Parquet por ano e download com registro (sem rede)."""

import hashlib
from pathlib import Path

import httpx
import pytest

from risco_energia_ce.errors import SourceUnavailableError
from risco_energia_ce.sources import ons
from risco_energia_ce.sources.http import make_client

RESOURCES = [
    {
        "name": "CurvaCarga-2019",
        "format": "PARQUET",
        "url": "https://s3/x/CURVA_CARGA_2019.parquet",
    },
    {"name": "CurvaCarga-2019", "format": "CSV", "url": "https://s3/x/CURVA_CARGA_2019.csv"},
    {
        "name": "CurvaCarga-2020",
        "format": "PARQUET",
        "url": "https://s3/x/CURVA_CARGA_2020.parquet",
    },
    {"name": "Dicionário de Dados", "format": "PDF", "url": "https://s3/x/dic.pdf"},
]


def test_yearly_parquet_picks_parquet_by_year_and_requires_all() -> None:
    assert ons.yearly_parquet(RESOURCES, [2019, 2020]) == {
        2019: "https://s3/x/CURVA_CARGA_2019.parquet",
        2020: "https://s3/x/CURVA_CARGA_2020.parquet",
    }
    with pytest.raises(SourceUnavailableError):
        ons.yearly_parquet(RESOURCES, [2019, 2021])


def test_package_resources_and_download_record_hashes(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/package_show"):
            assert request.url.params["id"] == "curva-carga"
            return httpx.Response(200, json={"result": {"resources": RESOURCES}})
        return httpx.Response(200, content=b"parquet " + request.url.path.encode())

    with make_client(transport=httpx.MockTransport(handler)) as client:
        urls = ons.yearly_parquet(ons.package_resources(client, ons.LOAD_DATASET), [2020])
        records = ons.download_years(client, urls, tmp_path)
    content = (tmp_path / "CURVA_CARGA_2020.parquet").read_bytes()
    assert records[0]["ano"] == 2020 and records[0]["arquivo"] == "CURVA_CARGA_2020.parquet"
    assert records[0]["sha256"] == hashlib.sha256(content).hexdigest()
