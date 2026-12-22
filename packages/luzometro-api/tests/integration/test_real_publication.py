"""Valida os arquivos de publicação reais, quando existem (pulado por padrão)."""

from pathlib import Path

import pytest

from luzometro_api.application.publishing import publication_name
from luzometro_api.domain.states import IBGE_PREFIXES, SUPPORTED_STATES
from luzometro_api.infrastructure.publication.file_reader import FileSnapshotReader

pytestmark = pytest.mark.integration
PUBLICATION_DIR = Path(__file__).resolve().parents[4] / "data" / "produto" / "publicacao"


@pytest.mark.parametrize("state", SUPPORTED_STATES)
def test_real_publication_is_valid_and_consistent(state: str) -> None:
    if not (PUBLICATION_DIR / publication_name(state)).exists():
        pytest.skip(f"sem {publication_name(state)} local (rode `risco product publish`)")
    snapshot = FileSnapshotReader(PUBLICATION_DIR, state).read()

    assert snapshot.meta.state.code == state
    assert len(snapshot.municipalities) == snapshot.meta.coverage.municipalities
    codes = [m.code for m in snapshot.municipalities] + [m.code for m in snapshot.without_sheet]
    assert len(set(codes)) == len(codes)
    assert all(code.startswith(IBGE_PREFIXES[state]) for code in codes)
    hidden = [c for m in snapshot.municipalities for c in m.circuits if c.hidden]
    assert all(c.customers is None and c.hours is None for c in hidden)
    if snapshot.distributor_pages is not None:  # esquema 3 (D-056)
        catalog = [d.code for d in snapshot.meta.distributors]
        assert [p.code for p in snapshot.distributor_pages] == catalog
        cities = [c for p in snapshot.distributor_pages for c in p.cities.with_sheet]
        assert all(c.name for c in cities)
        assert all(c.name for p in snapshot.distributor_pages for c in p.cities.without_sheet)
        assert all(
            c.hours is None and c.ratio is None and c.band is None for c in cities if c.hidden
        )
