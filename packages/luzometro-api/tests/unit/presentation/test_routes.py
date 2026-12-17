"""Rotas /v1 com o TestClient e portas falsas."""

from collections.abc import Callable
from dataclasses import replace

from fastapi.testclient import TestClient

from luzometro_fakes import NOBREAK, OfflineProducts, products_with


def _error(response: object) -> str:
    body = response.json()  # type: ignore[attr-defined]
    assert set(body) == {"error"} and set(body["error"]) == {"code", "message"}
    return str(body["error"]["code"])


def test_health_reports_each_state(
    client: TestClient, make_client: Callable[..., TestClient]
) -> None:
    r = client.get("/v1/health")
    assert r.status_code == 200
    generated = "2026-12-05T13:12:33Z"
    ce = {"state": "ce", "status": "ok", "version": "v1", "generatedAt": generated}
    sp = {"state": "sp", "status": "ok", "version": "s1", "generatedAt": generated}
    assert r.json() == {
        "status": "ok",
        "states": [{**ce, "dataUntil": "2026-09-30"}, {**sp, "dataUntil": "2026-10-31"}],
    }
    assert r.headers["cache-control"] == "no-store"
    assert make_client(unavailable=("sp",)).get("/v1/health").json()["status"] == "degraded"
    down = make_client(available=False).get("/v1/health")
    assert (down.status_code, down.json()["status"]) == (200, "unavailable")


def test_old_routes_serve_ceara_and_detail_follows_the_ibge_code(
    client: TestClient, make_client: Callable[..., TestClient]
) -> None:
    assert client.get("/v1/state").json()["municipalityCount"] == 2
    sp = client.get("/v1/municipalities/3550308")
    assert (sp.status_code, sp.json()["name"], sp.headers["etag"]) == (200, "São Paulo", '"s1"')
    rio = client.get("/v1/municipalities/3304557")
    assert rio.status_code == 404 and _error(rio) == "municipality_not_found"
    without_sp = make_client(unavailable=("sp",))
    assert without_sp.get("/v1/meta").status_code == 200
    r = without_sp.get("/v1/municipalities/3550308")
    assert r.status_code == 503 and _error(r) == "data_unavailable"


def test_data_routes_answer_503_without_data(make_client: Callable[..., TestClient]) -> None:
    r = make_client(available=False).get("/v1/meta")
    assert r.status_code == 503 and _error(r) == "data_unavailable"


def test_meta_is_camel_case_and_cached(client: TestClient) -> None:
    r = client.get("/v1/meta")
    body = r.json()
    assert r.status_code == 200
    assert body["forecast"]["weekLabel"] == "7 a 13 de dezembro de 2026"
    assert body["forecast"]["finalTest"]["week"] == {"predicted": 0.36, "observed": 0.376}
    assert body["coverage"]["minCustomersPerCircuit"] == 50
    assert body["notice"].startswith("São estimativas")
    assert r.headers["etag"] == '"v1"'
    assert r.headers["cache-control"] == (
        "public, max-age=300, stale-while-revalidate=60, stale-if-error=86400"
    )


def test_state(client: TestClient) -> None:
    body = client.get("/v1/state").json()
    assert body["municipalityCount"] == 2
    assert body["fewestHours"] == [{"code": "2304400", "name": "Fortaleza", "hours": 5.0}]
    assert body["season"]["scenarios"]["tipico"] == {"central": 5.1, "low": 4.0, "high": 6.4}


def test_municipality_list_and_detail(client: TestClient) -> None:
    items = client.get("/v1/municipalities").json()["items"]
    assert [m["name"] for m in items] == ["Abaiara", "Fortaleza"]
    assert set(items[0]) == {"code", "name", "customers", "hours", "position", "chances"}

    detail = client.get("/v1/municipalities/2304400").json()
    assert detail["circuitCount"] == 2
    assert detail["circuits"][1] == {
        "code": "ABC01C2",
        "hidden": True,
        "customers": None,
        "hours": None,
        "interruptions": None,
        "relevantDays": None,
        "chances": {"week": None, "month": None},
    }


def test_municipality_detail_brings_state_and_distributors(client: TestClient) -> None:
    mogi = client.get("/v1/municipalities/3530607").json()
    assert mogi["state"] == "sp"
    assert mogi["distributors"] == [
        {"code": "edp_sp", "name": "EDP SP"},
        {"code": "enel_sp", "name": "Enel SP"},
    ]
    assert mogi["highlights"]["rainySeasonShare"] is None and mogi["season"] is None
    fortaleza = client.get("/v1/municipalities/2304400").json()
    assert (fortaleza["state"], fortaleza["distributors"]) == (
        "ce",
        [{"code": "enel_ce", "name": "Enel CE"}],
    )


def test_city_without_sheet_has_its_own_error(client: TestClient) -> None:
    for code in ("3518800", "2300804"):
        r = client.get(f"/v1/municipalities/{code}")
        assert r.status_code == 404 and _error(r) == "municipality_without_sheet"
        assert r.headers["cache-control"] == "no-store"


def test_municipality_errors(client: TestClient) -> None:
    invalid = client.get("/v1/municipalities/123")
    unknown = client.get("/v1/municipalities/2399999")
    assert invalid.status_code == 422 and _error(invalid) == "invalid_municipality_code"
    assert unknown.status_code == 404 and _error(unknown) == "municipality_not_found"
    assert unknown.headers["cache-control"] == "no-store"


def test_showcase_and_photo(client: TestClient) -> None:
    body = client.get("/v1/showcase").json()
    assert body["products"][0]["photoPath"] == "/v1/showcase/photos/nobreak.webp"
    assert body["products"][0]["category"] == "energia-de-reserva"
    assert body["categories"] == [{"slug": "energia-de-reserva", "label": "Energia de reserva"}]
    assert body["advertiserFormUrl"].startswith("https://docs.google.com/")

    photo = client.get("/v1/showcase/photos/nobreak.webp")
    assert (photo.status_code, photo.content) == (200, b"RIFF-webp")
    assert photo.headers["content-type"] == "image/webp"
    other = client.get("/v1/showcase/photos/outra.webp")
    assert other.status_code == 404 and _error(other) == "photo_not_found"
    # %2F vira "/" antes do roteamento: nem chega à rota das fotos.
    escape = client.get("/v1/showcase/photos/..%2Fsegredo.webp")
    assert escape.status_code == 404 and _error(escape) in {"photo_not_found", "not_found"}


def test_showcase_comes_from_the_products_not_the_publication(
    make_client: Callable[..., TestClient],
) -> None:
    client = make_client(available=False)
    assert client.get("/v1/showcase").json()["products"][0]["title"] == "Nobreak 600 VA"
    assert client.get("/v1/showcase/photos/nobreak.webp").status_code == 200


def test_hidden_product_is_not_shown(make_client: Callable[..., TestClient]) -> None:
    client = make_client(products=products_with(replace(NOBREAK, active=False)))
    assert client.get("/v1/showcase").json()["products"] == []
    photo = client.get("/v1/showcase/photos/nobreak.webp")
    assert photo.status_code == 404 and _error(photo) == "photo_not_found"


def test_showcase_etag(client: TestClient) -> None:
    etag = client.get("/v1/showcase").headers["etag"]
    assert etag != '"v1"'  # a vitrine tem versão própria, não a da publicação
    assert client.get("/v1/showcase", headers={"If-None-Match": etag}).status_code == 304
    photo = client.get("/v1/showcase/photos/nobreak.webp")
    assert photo.headers["etag"] == '"nobreak.webp"'
    assert photo.headers["cache-control"] == "public, max-age=31536000, immutable"


def test_database_down_only_takes_the_showcase(make_client: Callable[..., TestClient]) -> None:
    client = make_client(products=OfflineProducts())
    for path in ("/v1/showcase", "/v1/showcase/photos/nobreak.webp"):
        r = client.get(path)
        assert r.status_code == 503 and _error(r) == "showcase_unavailable"
    assert client.get("/v1/state").status_code == 200  # os números de risco não dependem dele


def test_not_modified_when_the_client_has_this_version(client: TestClient) -> None:
    for tag in ('"v1"', 'W/"v1"', '"velha", "v1"'):
        r = client.get("/v1/state", headers={"If-None-Match": tag})
        assert (r.status_code, r.content, r.headers["etag"]) == (304, b"", '"v1"')
    assert client.get("/v1/state", headers={"If-None-Match": '"velha"'}).status_code == 200


def test_read_only_and_single_error_format(client: TestClient) -> None:
    head = client.head("/v1/meta")
    assert head.status_code == 200 and head.content == b""
    post = client.post("/v1/meta")
    assert post.status_code == 405 and _error(post) == "method_not_allowed"
    missing = client.get("/v1/nada")
    assert missing.status_code == 404 and _error(missing) == "not_found"


def test_docs_only_when_enabled(make_client: Callable[..., TestClient]) -> None:
    assert make_client().get("/docs").status_code == 404
    assert make_client().get("/openapi.json").status_code == 404
    assert make_client(docs_enabled=True).get("/openapi.json").status_code == 200


def test_security_headers(client: TestClient) -> None:
    r = client.get("/v1/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["referrer-policy"] == "no-referrer"
