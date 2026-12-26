"""Histórico das publicações no bucket: a cópia do arquivo e as chances por circuito."""

from dataclasses import replace
from datetime import UTC, datetime

from luzometro_api.application.history import ForecastRecord
from luzometro_api.application.publishing import LocalPublication
from luzometro_api.application.snapshot import Snapshot
from luzometro_api.application.use_cases.publishing.keep_history import KeepHistory
from luzometro_fakes import FakeForecastRecords, FakePublicationSource, InMemoryObjectStore

NOW = datetime(2026, 12, 29, 9, 25, 12, tzinfo=UTC)
FOLDER = "historico/ce/2026-12-29T092512Z/"


def _keep(
    store: InMemoryObjectStore, snapshot: Snapshot, record: ForecastRecord | None
) -> KeepHistory:
    publication = LocalPublication(b"publicada", replace(snapshot, generated_at=NOW))
    records = FakeForecastRecords({"ce": record} if record else {})
    return KeepHistory(FakePublicationSource({"ce": publication}), records, store)


def test_history_keeps_the_publication_and_the_chances(snapshot: Snapshot) -> None:
    store = InMemoryObjectStore()
    (result,) = _keep(store, snapshot, ForecastRecord(NOW, b"chances")).execute_all(("ce",))
    assert (result.state, result.folder, result.error) == ("ce", FOLDER, None)
    assert {k: v.content for k, v in store.objects.items()} == {
        FOLDER + "publicacao.json": b"publicada",
        FOLDER + "chances.json": b"chances",
    }


def test_repeating_the_same_publication_adds_nothing(snapshot: Snapshot) -> None:
    store = InMemoryObjectStore()
    keep = _keep(store, snapshot, ForecastRecord(NOW, b"chances"))
    keep.execute_all(("ce",))
    keep.execute_all(("ce",))
    assert len(store.objects) == 2


def test_chances_of_another_publication_are_not_mixed(snapshot: Snapshot) -> None:
    # Acontece quando uma trava devolve a versão anterior: as chances são da versão barrada.
    store = InMemoryObjectStore()
    other = ForecastRecord(NOW.replace(day=30), b"barradas")
    (result,) = _keep(store, snapshot, other).execute_all(("ce",))
    assert result.error is not None and "outra publicação" in result.error
    assert set(store.objects) == {FOLDER + "publicacao.json"}


def test_missing_chances_are_reported(snapshot: Snapshot) -> None:
    store = InMemoryObjectStore()
    (result,) = _keep(store, snapshot, None).execute_all(("ce",))
    assert result.error is not None
    assert set(store.objects) == {FOLDER + "publicacao.json"}


def test_storage_failure_is_reported(snapshot: Snapshot) -> None:
    store = InMemoryObjectStore()
    store.offline = True
    (result,) = _keep(store, snapshot, ForecastRecord(NOW, b"chances")).execute_all(("ce",))
    assert result.error is not None
