"""Casos de uso do envio ao bucket, com portas em memória."""

from collections.abc import Callable
from dataclasses import replace

import pytest

from luzometro_api.application.publishing import (
    DATABASE_KEY,
    MEDIA_PREFIX,
    LocalPublication,
    publication_key,
)
from luzometro_api.application.snapshot import Snapshot
from luzometro_api.application.use_cases.publishing.publish_products import (
    PublishedProducts,
    PublishProducts,
)
from luzometro_api.application.use_cases.publishing.push_publication import (
    PushedPublication,
    PushPublication,
)
from luzometro_api.domain.errors import (
    PhotoNotFoundError,
    ProductStoreUnavailableError,
    SnapshotUnavailableError,
)
from luzometro_fakes import (
    NOBREAK,
    WEBP,
    FakePhotos,
    FakePublicationSource,
    InMemoryObjectStore,
    products_with,
)

HIDDEN = replace(NOBREAK, url="https://meli.la/oculto", photo="oculto.webp", active=False)
BOTH_PHOTOS = {"nobreak.webp": WEBP, "oculto.webp": WEBP}


def test_push_sends_the_validated_file(snapshot: Snapshot) -> None:
    store = InMemoryObjectStore()
    source = FakePublicationSource({"ce": LocalPublication(b'{"ok": 1}', snapshot)})
    pushed = PushPublication(source, store).execute("ce")
    assert pushed == PushedPublication(snapshot.version, snapshot.generated_at, 9)
    assert store.objects[publication_key("ce")].content == b'{"ok": 1}'
    assert store.content_types[publication_key("ce")] == "application/json"


def test_push_without_a_valid_file_sends_nothing() -> None:
    store = InMemoryObjectStore()
    with pytest.raises(SnapshotUnavailableError):
        PushPublication(FakePublicationSource(), store).execute("ce")
    assert store.puts == []


def test_push_all_sends_each_valid_state_on_its_own(snapshot: Snapshot) -> None:
    store = InMemoryObjectStore()
    source = FakePublicationSource({"ce": LocalPublication(b'{"ce": 1}', snapshot)})
    results = PushPublication(source, store).execute_all(("ce", "sp"))
    assert [(r.state, r.pushed is not None, r.error) for r in results] == [
        ("ce", True, None),
        ("sp", False, "Não achei o arquivo de publicação de sp."),
    ]
    assert store.puts == [publication_key("ce")]


def test_push_all_reports_storage_failures(snapshot: Snapshot) -> None:
    store = InMemoryObjectStore()
    store.offline = True
    source = FakePublicationSource({"ce": LocalPublication(b"{}", snapshot)})
    (result,) = PushPublication(source, store).execute_all(("ce",))
    assert result.pushed is None and result.error is not None


def _publish(
    store: InMemoryObjectStore,
    photos: FakePhotos | None = None,
    export: Callable[[], bytes] = lambda: b"banco",
) -> PublishedProducts:
    library = photos if photos is not None else FakePhotos(BOTH_PHOTOS)
    return PublishProducts(products_with(NOBREAK, HIDDEN), library, export, store).execute()


def test_publish_sends_missing_photos_before_the_database() -> None:
    store = InMemoryObjectStore()
    result = _publish(store)
    assert result == PublishedProducts(active=1, photos_sent=("nobreak.webp",), database_size=5)
    assert store.puts == [MEDIA_PREFIX + "nobreak.webp", DATABASE_KEY]  # a do oculto não vai
    assert store.content_types[MEDIA_PREFIX + "nobreak.webp"] == "image/webp"
    assert _publish(store).photos_sent == ()  # a foto já está lá


def test_missing_photo_stops_before_the_database() -> None:
    store = InMemoryObjectStore()
    with pytest.raises(PhotoNotFoundError, match=r"nobreak\.webp"):
        _publish(store, photos=FakePhotos())
    assert DATABASE_KEY not in store.objects


def test_unreadable_database_sends_nothing() -> None:
    def broken() -> bytes:
        raise ProductStoreUnavailableError()

    store = InMemoryObjectStore()
    with pytest.raises(ProductStoreUnavailableError):
        _publish(store, export=broken)
    assert store.puts == []
