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
    PhotoNotFoundError,
    SnapshotUnavailableError,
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


def test_results_carry_the_snapshot_version(snapshot: Snapshot) -> None:
    reader = FakeReader(snapshot)
    assert GetMeta(reader).execute().version == "v1"
    assert GetState(reader).execute().value is snapshot.state


def test_health_reports_data_date_or_unavailable(snapshot: Snapshot) -> None:
    ok = GetHealth(FakeReader(snapshot)).execute()
    assert (ok.status, ok.version, ok.data_until) == ("ok", "v1", date(2026, 9, 30))
    assert GetHealth(FakeReader(None)).execute().status == "unavailable"


def test_data_use_cases_fail_without_data() -> None:
    with pytest.raises(SnapshotUnavailableError):
        GetMeta(FakeReader(None)).execute()


def test_municipalities_are_listed_alphabetically(snapshot: Snapshot) -> None:
    result = ListMunicipalities(FakeReader(snapshot)).execute()
    assert [m.name for m in result.value] == ["Abaiara", "Fortaleza"]


def test_get_municipality(snapshot: Snapshot) -> None:
    reader = FakeReader(snapshot)
    assert GetMunicipality(reader).execute("2304400").value.name == "Fortaleza"
    with pytest.raises(MunicipalityNotFoundError):
        GetMunicipality(reader).execute("2399999")


def test_invalid_code_is_rejected_before_reading(snapshot: Snapshot) -> None:
    reader = FakeReader(snapshot)
    with pytest.raises(InvalidMunicipalityCodeError):
        GetMunicipality(reader).execute("123")
    assert reader.calls == 0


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
