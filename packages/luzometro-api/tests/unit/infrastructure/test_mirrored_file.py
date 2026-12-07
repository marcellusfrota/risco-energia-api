"""Cópia local de um objeto do bucket (o /tmp da Lambda), com bucket em memória."""

from pathlib import Path

from luzometro_api.infrastructure.storage.mirrored_file import MirroredFile
from luzometro_fakes import InMemoryObjectStore, ManualClock

KEY = "publicacao/luzometro.json"
JSON = "application/json"


def _setup(
    tmp_path: Path,
) -> tuple[InMemoryObjectStore, ManualClock, list[int], Path, MirroredFile]:
    store, clock, changes = InMemoryObjectStore(), ManualClock(), []
    store.put(KEY, b"v1", JSON)
    local = tmp_path / "publicacao" / "luzometro.json"
    mirror = MirroredFile(
        store, KEY, local, interval_s=60, on_change=lambda: changes.append(1), clock=clock
    )
    return store, clock, changes, local, mirror


def test_downloads_then_waits_for_the_interval(tmp_path: Path) -> None:
    store, clock, changes, local, mirror = _setup(tmp_path)
    mirror.refresh()
    assert local.read_bytes() == b"v1" and changes == [1]
    store.put(KEY, b"v2", JSON)
    clock.now = 59
    mirror.refresh()
    assert local.read_bytes() == b"v1" and len(store.fetches) == 1
    clock.now = 60
    mirror.refresh()
    assert local.read_bytes() == b"v2" and changes == [1, 1]
    assert not list(local.parent.glob("*.tmp"))


def test_asks_with_the_etag_and_keeps_the_file_when_nothing_changed(tmp_path: Path) -> None:
    store, clock, changes, _, mirror = _setup(tmp_path)
    mirror.refresh()
    clock.now = 60
    mirror.refresh()
    assert store.fetches == [(KEY, None), (KEY, store.objects[KEY].etag)]
    assert changes == [1]


def test_bucket_failure_keeps_the_last_copy(tmp_path: Path) -> None:
    store, clock, _, local, mirror = _setup(tmp_path)
    mirror.refresh()
    store.offline = True
    clock.now = 60
    mirror.refresh()  # sem erro
    assert local.read_bytes() == b"v1"


def test_without_copy_or_bucket_nothing_is_written_and_nothing_raises(tmp_path: Path) -> None:
    store, clock, changes, local, mirror = _setup(tmp_path)
    store.offline = True
    mirror.refresh()
    store.offline = False
    del store.objects[KEY]
    clock.now = 60
    mirror.refresh()  # chave que não existe: também sem erro
    assert not local.exists() and changes == []


def test_a_deleted_copy_is_downloaded_again(tmp_path: Path) -> None:
    store, clock, _, local, mirror = _setup(tmp_path)
    mirror.refresh()
    local.unlink()
    clock.now = 60
    mirror.refresh()
    assert local.read_bytes() == b"v1" and store.fetches[-1] == (KEY, None)
