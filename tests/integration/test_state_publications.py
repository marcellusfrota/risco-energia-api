"""Arquivos reais de publicação (marcado; pulado sem os arquivos locais)."""

import json
from pathlib import Path

import pytest

pytestmark = pytest.mark.integration

PUBLICATION = Path(__file__).resolve().parents[2] / "data" / "produto" / "publicacao"


@pytest.mark.parametrize(("uf", "total"), [("ce", 184), ("sp", 645)])
def test_cities_with_and_without_sheet_cover_the_state(uf: str, total: int) -> None:
    path = PUBLICATION / f"{uf}.json"
    if not path.exists():
        pytest.skip(f"{path} ausente: rode `risco product publish --state {uf}`")
    payload = json.loads(path.read_text(encoding="utf-8"))
    data = payload["dados"]
    assert payload["versao_esquema"] == 2
    assert data["uf"]["sigla"] == uf.upper()
    assert len(data["municipios"]) + len(data["sem_ficha"]) == total
    assert {s["motivo"] for s in data["sem_ficha"]} <= {
        "atendida_por_vizinhos",
        "dados_incompletos",
        "sem_registros",
    }
