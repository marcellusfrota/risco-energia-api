"""Portas da API sobre as cópias do bucket."""

from luzometro_api.application.publishing import MEDIA_PREFIX
from luzometro_api.application.snapshot import Snapshot
from luzometro_api.infrastructure.storage.mirrored_ports import (
    MirroredPhotoStore,
    RefreshingProductReader,
    RefreshingSnapshotReader,
)
from luzometro_fakes import (
    NOBREAK,
    WEBP,
    FakePhotos,
    FakeReader,
    InMemoryObjectStore,
    products_with,
)


def test_readers_refresh_before_reading(snapshot: Snapshot) -> None:
    calls: list[str] = []
    reader = RefreshingSnapshotReader(lambda: calls.append("publicação"), FakeReader(snapshot))
    products = RefreshingProductReader(lambda: calls.append("banco"), products_with(NOBREAK))
    assert reader.read() is snapshot
    assert [p.title for p in products.list_active()] == ["Nobreak 600 VA"]
    assert calls == ["publicação", "banco"]


def test_photos_come_from_the_bucket_once() -> None:
    store, local = InMemoryObjectStore(), FakePhotos()
    store.put(MEDIA_PREFIX + "a.webp", WEBP, "image/webp")
    photos = MirroredPhotoStore(store, local)
    assert photos.read_photo("a.webp") == WEBP
    assert photos.read_photo("a.webp") == WEBP
    assert store.fetches == [(MEDIA_PREFIX + "a.webp", None)]
    assert local.photos == {"a.webp": WEBP}


def test_unknown_invalid_or_unreachable_photos_are_none() -> None:
    store = InMemoryObjectStore()
    photos = MirroredPhotoStore(store, FakePhotos())
    assert photos.read_photo("falta.webp") is None
    assert photos.read_photo("../fora.webp") is None  # nome inválido nem chega ao bucket
    store.offline = True
    assert photos.read_photo("outra.webp") is None
    assert store.fetches == [
        (MEDIA_PREFIX + "falta.webp", None),
        (MEDIA_PREFIX + "outra.webp", None),
    ]
