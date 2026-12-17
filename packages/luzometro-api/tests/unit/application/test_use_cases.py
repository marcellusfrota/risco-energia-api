"""Casos de uso com portas falsas."""

from dataclasses import replace
from datetime import date

import pytest

from luzometro_api.application.snapshot import Snapshot
from luzometro_api.application.use_cases.get_health import GetHealth
from luzometro_api.application.use_cases.get_meta import GetMeta
from luzometro_api.application.use_cases.get_municipality import GetMunicipality
from luzometro_api.application.use_cases.get_showcase import GetShowcase
from luzometro_api.application.use_cases.get_showcase_photo import GetShowcasePhoto
from luzometro_api.application.use_cases.get_state import GetState
from luzometro_api.application.use_cases.list_municipalities import ListMunicipalities
from luzometro_api.domain.errors import (
    InvalidMunicipalityCodeError,
    MunicipalityNotFoundError,
    MunicipalityWithoutSheetError,
    PhotoNotFoundError,
    SnapshotUnavailableError,
    UnknownStateError,
)
from luzometro_fakes import (
    FORM,
    NOBREAK,
    NOW,
    FakePhotos,
    FakeReader,
    InMemoryProducts,
    products_with,
)

HIDDEN = replace(NOBREAK, url="https://loja.example/oculto", photo="oculta.webp", active=False)


def _readers(ce: Snapshot | None, sp: Snapshot | None = None) -> dict[str, FakeReader]:
    return {"ce": FakeReader(ce), "sp": FakeReader(sp)}


def test_results_carry_the_snapshot_version(snapshot: Snapshot, sp_snapshot: Snapshot) -> None:
    readers = _readers(snapshot, sp_snapshot)
    assert GetMeta(readers).execute("ce").version == "v1"
    assert GetState(readers).execute("sp").value is sp_snapshot.state


def test_unknown_state_is_rejected(snapshot: Snapshot) -> None:
    with pytest.raises(UnknownStateError):
        GetMeta(_readers(snapshot)).execute("rj")


def test_health_reports_each_state(snapshot: Snapshot) -> None:
    health = GetHealth(_readers(snapshot)).execute()
    assert health.status == "degraded"
    assert [(s.state, s.status, s.version, s.data_until) for s in health.states] == [
        ("ce", "ok", "v1", date(2026, 9, 30)),
        ("sp", "unavailable", None, None),
    ]
    assert GetHealth(_readers(snapshot, snapshot)).execute().status == "ok"
    assert GetHealth(_readers(None)).execute().status == "unavailable"


def test_data_use_cases_fail_without_data() -> None:
    with pytest.raises(SnapshotUnavailableError):
        GetMeta(_readers(None)).execute("ce")


def test_municipalities_are_listed_alphabetically(snapshot: Snapshot) -> None:
    result = ListMunicipalities(_readers(snapshot)).execute("ce")
    assert [m.name for m in result.value] == ["Abaiara", "Fortaleza"]


def test_municipality_is_read_from_the_state_of_its_ibge_code(
    snapshot: Snapshot, sp_snapshot: Snapshot
) -> None:
    readers = _readers(snapshot, sp_snapshot)
    assert GetMunicipality(readers).execute("2304400").value.name == "Fortaleza"
    result = GetMunicipality(readers).execute("3550308")
    assert (result.value.name, result.version) == ("São Paulo", "s1")
    with pytest.raises(MunicipalityNotFoundError):
        GetMunicipality(readers).execute("2399999")


def test_municipality_outside_the_product_is_not_read(snapshot: Snapshot) -> None:
    readers = _readers(snapshot)
    with pytest.raises(MunicipalityNotFoundError):
        GetMunicipality(readers).execute("3304557")
    assert all(r.calls == 0 for r in readers.values())


def test_city_without_sheet_is_told_apart(snapshot: Snapshot, sp_snapshot: Snapshot) -> None:
    readers = _readers(snapshot, sp_snapshot)
    for code in ("3519055", "2300804"):
        with pytest.raises(MunicipalityWithoutSheetError):
            GetMunicipality(readers).execute(code)


def test_invalid_code_is_rejected_before_reading(snapshot: Snapshot) -> None:
    readers = _readers(snapshot)
    with pytest.raises(InvalidMunicipalityCodeError):
        GetMunicipality(readers).execute("123")
    assert all(r.calls == 0 for r in readers.values())


def test_showcase_shows_the_active_products_in_order() -> None:
    repo = products_with(
        replace(NOBREAK, url="https://loja.example/b", title="B", position=1),
        replace(NOBREAK, url="https://loja.example/a", title="A", position=0),
        HIDDEN,
    )
    showcase = GetShowcase(repo, FORM).execute().value
    assert [p.title for p in showcase.products] == ["A", "B"]
    assert showcase.advertiser_form_url == FORM


def test_showcase_version_changes_only_with_what_is_shown() -> None:
    repo = products_with(NOBREAK)
    first = GetShowcase(repo, FORM).execute().version
    assert GetShowcase(repo, FORM).execute().version == first
    repo.add(HIDDEN, NOW)
    assert GetShowcase(repo, FORM).execute().version == first  # oculto não aparece
    assert GetShowcase(repo, None).execute().version != first
    repo.add(replace(NOBREAK, url="https://loja.example/novo"), NOW)
    assert GetShowcase(repo, FORM).execute().version != first


def test_empty_showcase() -> None:
    result = GetShowcase(InMemoryProducts(), None).execute()
    assert result.value.products == () and result.value.advertiser_form_url is None
    assert result.version


def test_showcase_photo() -> None:
    photos = FakePhotos({"nobreak.webp": b"img", "antiga.webp": b"old", "oculta.webp": b"x"})
    use_case = GetShowcasePhoto(products_with(NOBREAK, HIDDEN), photos)

    result = use_case.execute("nobreak.webp")
    assert (result.value.media_type, result.value.content) == ("image/webp", b"img")
    assert result.version == "nobreak.webp"  # o nome vem do conteúdo
    for name in ("antiga.webp", "oculta.webp"):  # sem produto ou de produto oculto
        with pytest.raises(PhotoNotFoundError):
            use_case.execute(name)


def test_unsafe_photo_name_never_reaches_the_store() -> None:
    photos = FakePhotos({})
    with pytest.raises(PhotoNotFoundError):
        GetShowcasePhoto(products_with(NOBREAK), photos).execute("../segredo.webp")
    assert photos.calls == 0


def test_missing_photo_file_is_not_found() -> None:
    with pytest.raises(PhotoNotFoundError):
        GetShowcasePhoto(products_with(NOBREAK), FakePhotos({})).execute("nobreak.webp")
