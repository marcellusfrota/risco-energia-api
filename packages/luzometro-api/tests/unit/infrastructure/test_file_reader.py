"""Leitor do arquivo de publicação de um estado: recarga e arquivo inválido."""

import hashlib
import json
import os
from pathlib import Path
from typing import Any

import pytest

from luzometro_api.domain.errors import SnapshotUnavailableError
from luzometro_api.infrastructure.publication import file_reader
from luzometro_api.infrastructure.publication.file_reader import FileSnapshotReader
from luzometro_pages import with_pages


def _write(directory: Path, content: bytes, mtime_ns: int, name: str = "ce.json") -> None:
    path = directory / name
    path.write_bytes(content)
    os.utime(path, ns=(mtime_ns, mtime_ns))


def _bytes(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, ensure_ascii=False).encode()


@pytest.fixture
def parses(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Versões convertidas pelo leitor, para saber quando ele releu o arquivo."""
    seen: list[str] = []
    original = file_reader.parse_publication

    def counting(raw: bytes, state: str) -> Any:
        snapshot = original(raw, state)
        seen.append(snapshot.version)
        return snapshot

    monkeypatch.setattr(file_reader, "parse_publication", counting)
    return seen


def test_no_file_means_unavailable(tmp_path: Path) -> None:
    with pytest.raises(SnapshotUnavailableError):
        FileSnapshotReader(tmp_path, "ce").read()


def test_version_is_the_sha256_and_unchanged_file_is_not_reread(
    tmp_path: Path, payload: dict[str, Any], parses: list[str]
) -> None:
    content = _bytes(payload)
    _write(tmp_path, content, 1_000)
    reader = FileSnapshotReader(tmp_path, "ce")

    first = reader.read()
    second = reader.read()

    assert first.version == hashlib.sha256(content).hexdigest()
    assert second is first
    assert len(parses) == 1


def test_changed_file_is_reloaded(tmp_path: Path, payload: dict[str, Any]) -> None:
    _write(tmp_path, _bytes(payload), 1_000)
    reader = FileSnapshotReader(tmp_path, "ce")
    old = reader.read().version

    payload["dados"]["gerado_em_rotulo"] = "6 de dezembro de 2026"
    _write(tmp_path, _bytes(payload), 2_000)

    assert reader.read().version != old
    assert reader.read().meta.generated_label == "6 de dezembro de 2026"


def test_invalid_new_file_keeps_the_previous_one(
    tmp_path: Path, payload: dict[str, Any], parses: list[str]
) -> None:
    _write(tmp_path, _bytes(payload), 1_000)
    reader = FileSnapshotReader(tmp_path, "ce")
    good = reader.read().version

    _write(tmp_path, b'{"versao_esquema": 2, "quebrado"', 2_000)

    assert reader.read().version == good
    assert reader.read().version == good
    assert len(parses) == 1  # o arquivo quebrado não é relido a cada pedido


def test_invalid_schema_3_file_keeps_the_previous_one(
    tmp_path: Path, sp_payload: dict[str, Any]
) -> None:
    good = with_pages(sp_payload)
    _write(tmp_path, _bytes(good), 1_000, "sp.json")
    reader = FileSnapshotReader(tmp_path, "sp")
    first = reader.read()

    broken = with_pages(sp_payload)
    del broken["dados"]["distribuidoras"][1]["pagina"]  # esquema 3 sem a página da EDP SP
    _write(tmp_path, _bytes(broken), 2_000, "sp.json")

    again = reader.read()
    assert again.version == first.version
    assert again.distributor_pages is not None and len(again.distributor_pages) == 2


def test_invalid_first_file_means_unavailable(tmp_path: Path) -> None:
    _write(tmp_path, b"{}", 1_000)
    with pytest.raises(SnapshotUnavailableError):
        FileSnapshotReader(tmp_path, "ce").read()


def test_each_state_reads_its_own_file(
    tmp_path: Path, payload: dict[str, Any], sp_payload: dict[str, Any]
) -> None:
    _write(tmp_path, _bytes(payload), 1_000)
    _write(tmp_path, _bytes(sp_payload), 1_000, "sp.json")
    assert FileSnapshotReader(tmp_path, "ce").read().meta.state.code == "ce"
    assert FileSnapshotReader(tmp_path, "sp").read().meta.state.code == "sp"


def test_file_with_another_state_is_not_served(tmp_path: Path, sp_payload: dict[str, Any]) -> None:
    _write(tmp_path, _bytes(sp_payload), 1_000)  # dados de SP gravados em ce.json
    with pytest.raises(SnapshotUnavailableError):
        FileSnapshotReader(tmp_path, "ce").read()
