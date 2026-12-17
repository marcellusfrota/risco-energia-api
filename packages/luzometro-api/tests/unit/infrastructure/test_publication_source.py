"""Arquivo de publicação local de um estado, validado antes do envio."""

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from luzometro_api.domain.errors import SnapshotUnavailableError
from luzometro_api.infrastructure.publication.local_source import LocalPublicationSource


def test_loads_and_validates(tmp_path: Path, payload: dict[str, Any]) -> None:
    raw = json.dumps(payload).encode("utf-8")
    (tmp_path / "ce.json").write_bytes(raw)
    loaded = LocalPublicationSource(tmp_path).load("ce")
    assert loaded.content == raw
    assert loaded.snapshot.version == hashlib.sha256(raw).hexdigest()


def test_missing_file_says_to_run_the_routine(tmp_path: Path) -> None:
    with pytest.raises(SnapshotUnavailableError, match="risco update"):
        LocalPublicationSource(tmp_path).load("sp")


def test_invalid_file_is_not_sent(tmp_path: Path) -> None:
    (tmp_path / "ce.json").write_bytes(b'{"versao_esquema": 2}')
    with pytest.raises(SnapshotUnavailableError, match="validação"):
        LocalPublicationSource(tmp_path).load("ce")


def test_file_with_another_state_is_not_sent(tmp_path: Path, payload: dict[str, Any]) -> None:
    (tmp_path / "sp.json").write_bytes(json.dumps(payload).encode("utf-8"))
    with pytest.raises(SnapshotUnavailableError, match="validação"):
        LocalPublicationSource(tmp_path).load("sp")
