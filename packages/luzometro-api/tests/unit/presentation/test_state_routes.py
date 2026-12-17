"""Rotas por estado (/v1/states…), com portas falsas (D-054)."""

from collections.abc import Callable
from typing import Any

from fastapi.testclient import TestClient


def _error(response: Any) -> str:
    return str(response.json()["error"]["code"])


def test_states_list(client: TestClient, make_client: Callable[..., TestClient]) -> None:
    r = client.get("/v1/states")
    ce = {"code": "ce", "abbreviation": "CE", "name": "Ceará", "municipalityCount": 2}
    sp = {"code": "sp", "abbreviation": "SP", "name": "São Paulo", "municipalityCount": 2}
    assert r.json() == {
        "items": [{**ce, "dataUntil": "2026-09-30"}, {**sp, "dataUntil": "2026-10-31"}]
    }
    only_ce = make_client(unavailable=("sp",)).get("/v1/states")
    assert [s["code"] for s in only_ce.json()["items"]] == ["ce"]
    assert only_ce.headers["etag"] != r.headers["etag"]


def test_state_overview(client: TestClient) -> None:
    sp = client.get("/v1/states/sp")
    assert sp.status_code == 200 and sp.headers["etag"] == '"s1"'
    assert sp.json()["season"] is None
    assert sp.json()["highlights"]["rainySeasonShare"] is None
    assert client.get("/v1/states/ce").json() == client.get("/v1/state").json()


def test_state_meta(client: TestClient) -> None:
    sp = client.get("/v1/states/sp/meta").json()
    assert sp["state"] == {"code": "sp", "abbreviation": "SP", "name": "São Paulo"}
    sheet = sp["sheet"]
    assert (sheet["months"], sheet["excludedMonths"], sheet["excludedLabel"]) == (
        9,
        ["2026-09-01"],
        "setembro de 2026",
    )
    assert sp["distributors"][1] == {
        "code": "edp_sp",
        "name": "EDP SP",
        "notes": {
            "week": [{"criterion": "ece", "value": 0.042, "limit": 0.03}],
            "month": [{"criterion": "ece", "value": 0.052, "limit": 0.05}],
        },
    }
    assert sp["season"] is None and sp["forecast"]["finalTest"] is not None
    ce = client.get("/v1/states/ce/meta").json()
    old = client.get("/v1/meta").json()
    new_keys = {"state", "distributors", "sheet"}
    assert {k: v for k, v in ce.items() if k not in new_keys} == {
        k: v for k, v in old.items() if k != "sheet"
    }
    new_sheet = {"months": 12, "excludedMonths": [], "excludedLabel": None}
    assert ce["sheet"] == {**old["sheet"], **new_sheet}


def test_state_cities_with_and_without_sheet(client: TestClient) -> None:
    items = client.get("/v1/states/sp/municipalities").json()["items"]
    assert [i["name"] for i in items] == ["Guarulhos", "Holambra", "Mogi das Cruzes", "São Paulo"]
    assert items[1] == {
        "code": "3519055",
        "name": "Holambra",
        "distributors": [],
        "customers": None,
        "hours": None,
        "position": None,
        "chances": None,
        "withoutSheet": "no_records",
    }
    assert items[2]["distributors"] == ["edp_sp", "enel_sp"]
    assert items[3]["withoutSheet"] is None
    assert items[3]["chances"] == {"week": 0.4, "month": 0.8}
    ce = client.get("/v1/states/ce/municipalities").json()["items"]
    assert [(i["name"], i["withoutSheet"]) for i in ce] == [
        ("Abaiara", None),
        ("Antonina do Norte", "served_by_neighbors"),
        ("Fortaleza", None),
    ]


def test_unknown_state(client: TestClient) -> None:
    for path in (
        "/v1/states/rj",
        "/v1/states/SP",
        "/v1/states/rj/meta",
        "/v1/states/rj/municipalities",
    ):
        r = client.get(path)
        assert r.status_code == 404 and _error(r) == "unknown_state", path


def test_unavailable_state_only_takes_its_routes(make_client: Callable[..., TestClient]) -> None:
    client = make_client(unavailable=("sp",))
    r = client.get("/v1/states/sp/meta")
    assert r.status_code == 503 and _error(r) == "data_unavailable"
    assert client.get("/v1/states/ce/meta").status_code == 200


def test_each_state_has_its_own_etag(client: TestClient) -> None:
    assert client.get("/v1/states/ce").headers["etag"] == '"v1"'
    assert client.get("/v1/states/sp", headers={"If-None-Match": '"v1"'}).status_code == 200
    assert client.get("/v1/states/sp", headers={"If-None-Match": '"s1"'}).status_code == 304
