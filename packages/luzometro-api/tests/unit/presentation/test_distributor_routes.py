"""Rotas /v1/states/{uf}/distributors (D-056): listagem, página, formato do código e transição
entre os esquemas 2 e 3."""

from collections.abc import Callable
from typing import Any

import pytest
from fastapi.testclient import TestClient

from luzometro_api.application.snapshot import Snapshot
from luzometro_api.infrastructure.publication.mapper import to_snapshot
from luzometro_api.infrastructure.publication.schema import PublicationFile
from luzometro_pages import with_pages


@pytest.fixture
def pages_client(
    make_client: Callable[..., TestClient], pages_snapshot: Snapshot, sp_pages_snapshot: Snapshot
) -> TestClient:
    return make_client(snapshots={"ce": pages_snapshot, "sp": sp_pages_snapshot})


def test_list_route(pages_client: TestClient, sp_pages_snapshot: Snapshot) -> None:
    r = pages_client.get("/v1/states/sp/distributors")
    assert r.status_code == 200 and r.headers["etag"] == '"s3"'
    body = r.json()
    assert body["dataUntil"] == sp_pages_snapshot.meta.forecast.data_until.isoformat()
    assert body["items"][0] == {
        "code": "edp_sp",
        "name": "EDP SP",
        "customers": 3000,
        "circuits": 2,
        "municipalitiesWithSheet": 1,
        "municipalitiesWithoutSheet": 1,
    }
    assert [i["code"] for i in body["items"]] == ["edp_sp", "enel_sp"]


def test_page_route_shapes_hidden_and_without_sheet_cities(
    make_client: Callable[..., TestClient], pages_snapshot: Snapshot, sp_payload: dict[str, Any]
) -> None:
    doc = with_pages(sp_payload)
    lines = doc["dados"]["distribuidoras"][1]["pagina"]["cidades"]["linhas"]
    lines[0] = {"codigo": "3530607", "dividida": True, "oculto": True}  # Mogi das Cruzes, EDP SP
    sp = to_snapshot(PublicationFile.model_validate(doc), "s3")
    client = make_client(snapshots={"ce": pages_snapshot, "sp": sp})

    body = client.get("/v1/states/sp/distributors/edp_sp").json()

    assert (body["code"], body["name"]) == ("edp_sp", "EDP SP")
    assert body["cities"]["withSheet"] == [
        {
            "code": "3530607",
            "name": "Mogi das Cruzes",
            "divided": True,
            "hidden": True,
            "hours": None,
            "ratio": None,
            "band": None,
        }
    ]
    assert body["cities"]["withoutSheet"] == [
        {"code": "3518800", "name": "Guarulhos", "reason": "incomplete_data"}
    ]
    assert body["cities"]["meanHours"] == 13.5
    recent = body["series"]["recent"]
    assert recent["monthsOut"] == [9] and recent["previousYear"] == 2025
    assert recent["current"]["exclusions"]["notExcluded"] == 0.6
    assert body["series"]["years"][1] == {
        "year": 2026,
        "hours": None,
        "interruptions": None,
        "missingMonths": ["2026-09-01"],
        "worstDaysShare": None,
        "exclusions": None,
    }
    quality = body["dataQuality"]
    assert quality["missingMonths"] == ["2022-09-01"] and quality["lastPublishedMonth"] == "2026-09"
    assert quality["byYear"][0]["causesWithoutGroup"] is None
    assert quality["municipalityAccuracy"] == {"year": 2026, "hits": 90, "total": 100}
    assert len(body["character"]["startHourShares"]) == 24
    assert body["character"]["duration"] == {
        "medianMinutes": 49,
        "shareOver4h": 0.125,
        "shareOver24h": 0.0027,
    }
    assert body["character"]["worstDays"]["days"] == [{"day": "2026-01-27", "share": 0.02}]
    assert body["header"]["dividedMunicipalities"] == 1
    assert body["model"]["week"]["criteria"] == [
        {"criterion": "brier_skill", "value": 0.2, "limit": 0.0, "within": True}
    ]


def test_etag_and_head(pages_client: TestClient) -> None:
    r = pages_client.get("/v1/states/ce/distributors/enel_ce")
    assert r.status_code == 200 and r.headers["etag"] == '"v3"'
    again = pages_client.get(
        "/v1/states/ce/distributors/enel_ce", headers={"If-None-Match": r.headers["etag"]}
    )
    assert again.status_code == 304
    head = pages_client.head("/v1/states/ce/distributors")
    assert head.status_code == 200 and head.content == b""


@pytest.mark.parametrize(
    ("path", "status", "code"),
    [
        ("/v1/states/sp/distributors/enel-sp", 422, "invalid_request"),
        ("/v1/states/sp/distributors/ENEL_SP", 422, "invalid_request"),
        ("/v1/states/sp/distributors/" + "a" * 41, 422, "invalid_request"),
        ("/v1/states/sp/distributors/enel_rj", 404, "distributor_not_found"),
        ("/v1/states/xx/distributors", 404, "unknown_state"),
        ("/v1/states/xx/distributors/enel_sp", 404, "unknown_state"),
    ],
)
def test_distributor_code_format(
    pages_client: TestClient, path: str, status: int, code: str
) -> None:
    r = pages_client.get(path)
    assert r.status_code == status and r.json()["error"]["code"] == code
    assert "enel-sp" not in r.text and "ENEL_SP" not in r.text


def test_states_in_different_schemas_answer_independently(
    make_client: Callable[..., TestClient], pages_snapshot: Snapshot, sp_snapshot: Snapshot
) -> None:
    client = make_client(snapshots={"ce": pages_snapshot, "sp": sp_snapshot})
    assert client.get("/v1/states/ce/distributors").status_code == 200
    for path in ("/v1/states/sp/distributors", "/v1/states/sp/distributors/enel_sp"):
        r = client.get(path)
        assert r.status_code == 404
        assert r.json()["error"]["code"] == "distributor_pages_unavailable"


OLD_ROUTES = [
    "/v1/meta",
    "/v1/state",
    "/v1/municipalities",
    "/v1/municipalities/2304400",
    "/v1/municipalities/3550308",
    "/v1/municipalities/3518800",
    "/v1/states",
    "/v1/states/ce",
    "/v1/states/ce/meta",
    "/v1/states/ce/municipalities",
    "/v1/states/sp",
    "/v1/states/sp/meta",
    "/v1/states/sp/municipalities",
]


def test_schema_3_serves_the_same_old_routes(client: TestClient, pages_client: TestClient) -> None:
    for path in OLD_ROUTES:
        before, after = client.get(path), pages_client.get(path)
        assert (before.status_code, before.json()) == (after.status_code, after.json()), path


def test_unavailable_data_is_503(make_client: Callable[..., TestClient]) -> None:
    client = make_client(available=False)
    for path in ("/v1/states/ce/distributors", "/v1/states/ce/distributors/enel_ce"):
        r = client.get(path)
        assert r.status_code == 503 and r.json()["error"]["code"] == "data_unavailable"
