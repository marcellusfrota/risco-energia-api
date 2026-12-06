"""Valida o arquivo de publicação real, quando ele existe (pulado por padrão)."""

from pathlib import Path

import pytest

from luzometro_api.infrastructure.publication.file_reader import (
    PUBLICATION_FILE,
    FileSnapshotReader,
)

pytestmark = pytest.mark.integration
PUBLICATION_DIR = Path(__file__).resolve().parents[4] / "data" / "produto" / "publicacao"


def test_real_publication_is_valid_and_consistent() -> None:
    if not (PUBLICATION_DIR / PUBLICATION_FILE).exists():
        pytest.skip("sem arquivo de publicação local (rode `risco build-site`)")
    reader = FileSnapshotReader(PUBLICATION_DIR)

    snapshot = reader.read()

    assert len(snapshot.municipalities) == snapshot.meta.coverage.municipalities
    assert len({m.code for m in snapshot.municipalities}) == len(snapshot.municipalities)
    hidden = [c for m in snapshot.municipalities for c in m.circuits if c.hidden]
    assert all(c.customers is None and c.hours is None for c in hidden)
