"""Buscar e enviar o conjunto de arquivos da rotina na nuvem (D-066), com armazenamento em
memória: o que chega é igual ao que saiu, e um envio interrompido não estraga o anterior."""

from pathlib import Path

import pytest

from luzometro_api.application.bundle import BundleEntry, sha256_of
from luzometro_api.application.use_cases.bundle.pull import PullBundle
from luzometro_api.application.use_cases.bundle.push import PushBundle
from luzometro_api.domain.errors import (
    BundleIntegrityError,
    StorageUnavailableError,
    StoredObjectNotFoundError,
)
from luzometro_fakes import InMemoryBundleStore

FILES = {"estado": ["data/estado.json"], "publicacao": ["data/sp/painel.parquet", "data/z.json"]}


def _fill(root: Path, version: str = "1") -> None:
    for names in FILES.values():
        for name in names:
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f"{name} v{version}", encoding="utf-8")


def _texts(root: Path) -> set[str]:
    return {p.read_text(encoding="utf-8") for p in root.rglob("*") if p.is_file()}


@pytest.fixture
def source(tmp_path: Path) -> Path:
    root = tmp_path / "origem"
    _fill(root)
    return root


@pytest.fixture
def target(tmp_path: Path) -> Path:
    return tmp_path / "destino"


def test_push_then_pull_restores_identical_files(source: Path, target: Path) -> None:
    store = InMemoryBundleStore()
    pushed = PushBundle(store, source).execute(FILES)
    pulled = PullBundle(store, target).execute(["estado", "publicacao"])
    for names in FILES.values():
        for name in names:
            assert (target / name).read_bytes() == (source / name).read_bytes()
    assert (pushed.changed, pushed.unchanged) == (3, 0)
    assert (pulled.changed, pulled.unchanged, pulled.size) == (3, 0, pushed.size)


def test_pull_brings_only_the_groups_asked(source: Path, target: Path) -> None:
    store = InMemoryBundleStore()
    PushBundle(store, source).execute(FILES)
    PullBundle(store, target).execute(["estado"])
    assert _texts(target) == {"data/estado.json v1"}


def test_push_uploads_only_changed_files(source: Path) -> None:
    store = InMemoryBundleStore()
    PushBundle(store, source).execute(FILES)
    store.calls.clear()
    (source / "data/z.json").write_text("novo", encoding="utf-8")
    result = PushBundle(store, source).execute(FILES)
    assert store.calls == ["upload rotina/arquivos/data/z.json", "write_index"]
    assert (result.changed, result.unchanged, result.size) == (1, 2, 4)


def test_push_without_changes_writes_nothing(source: Path) -> None:
    store = InMemoryBundleStore()
    PushBundle(store, source).execute(FILES)
    store.calls.clear()
    PushBundle(store, source).execute(FILES)
    assert store.calls == []


def test_interrupted_push_keeps_the_previous_bundle_readable(source: Path, target: Path) -> None:
    store = InMemoryBundleStore()
    PushBundle(store, source).execute(FILES)
    _fill(source, version="2")
    store.fail_after_uploads = 1
    with pytest.raises(StorageUnavailableError):
        PushBundle(store, source).execute(FILES)
    PullBundle(store, target).execute(["estado", "publicacao"])
    # Um arquivo novo já subiu, mas o índice ainda aponta para as três versões antigas.
    assert _texts(target) == {f"{n} v1" for names in FILES.values() for n in names}


def test_push_keeps_the_groups_not_listed(source: Path, target: Path) -> None:
    store = InMemoryBundleStore()
    PushBundle(store, source).execute(FILES)
    (source / "data/estado.json").write_text("novo", encoding="utf-8")
    PushBundle(store, source).execute({"estado": FILES["estado"]})
    PullBundle(store, target).execute(["estado", "publicacao"])
    assert _texts(target) == {"novo", "data/sp/painel.parquet v1", "data/z.json v1"}


def test_push_drops_files_that_left_a_listed_group(source: Path) -> None:
    store = InMemoryBundleStore()
    PushBundle(store, source).execute(FILES)
    PushBundle(store, source).execute({"publicacao": ["data/z.json"]})
    assert [e.path for e in store.read_index()] == ["data/estado.json", "data/z.json"]


def test_push_with_a_missing_file_sends_nothing(source: Path) -> None:
    store = InMemoryBundleStore()
    (source / "data/z.json").unlink()
    with pytest.raises(BundleIntegrityError, match=r"data/z\.json"):
        PushBundle(store, source).execute(FILES)
    assert store.calls == []


def test_pull_rejects_wrong_content_and_keeps_the_local_file(source: Path, target: Path) -> None:
    store = InMemoryBundleStore()
    PushBundle(store, source).execute(FILES)
    _fill(target, version="0")
    store.corrupt("rotina/arquivos/data/estado.json")
    with pytest.raises(BundleIntegrityError, match=r"data/estado\.json"):
        PullBundle(store, target).execute(["estado"])
    assert (target / "data/estado.json").read_text(encoding="utf-8") == "data/estado.json v0"
    assert len([p for p in target.rglob("*") if p.is_file()]) == 3  # sem sobra de download


def test_pull_skips_files_already_equal(source: Path, target: Path) -> None:
    store = InMemoryBundleStore()
    PushBundle(store, source).execute(FILES)
    _fill(target)
    store.calls.clear()
    result = PullBundle(store, target).execute(["publicacao"])
    assert store.calls == []
    assert (result.changed, result.unchanged, result.size) == (0, 2, 0)


@pytest.mark.parametrize("path", ["../fora.txt", "/etc/x", "C:/x", "a/../../x", "a\\b", ""])
def test_paths_outside_the_root_are_refused(tmp_path: Path, target: Path, path: str) -> None:
    store = InMemoryBundleStore()
    content = tmp_path / "x"
    content.write_text("x", encoding="utf-8")
    version = store.upload(content, "rotina/arquivos/x")
    store.write_index([BundleEntry(path, "estado", sha256_of(content), 1, version)])
    with pytest.raises(BundleIntegrityError, match="fora"):
        PullBundle(store, target).execute(["estado"])
    with pytest.raises(BundleIntegrityError, match="fora"):
        PushBundle(store, tmp_path).execute({"estado": [path]})
    assert not target.exists()


def test_pull_needs_a_bundle_and_a_known_group(source: Path, target: Path) -> None:
    store = InMemoryBundleStore()
    with pytest.raises(StoredObjectNotFoundError):
        PullBundle(store, target).execute(["estado"])
    PushBundle(store, source).execute(FILES)
    with pytest.raises(BundleIntegrityError, match="inventado"):
        PullBundle(store, target).execute(["estado", "inventado"])
