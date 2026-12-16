"""Cidades sem ficha (D-054 §5.6): motivo pela mesma medida da D-049."""

import json
from pathlib import Path

import pandas as pd
import pytest

from risco_energia_ce.errors import DataSchemaError
from risco_energia_ce.product.without_sheet import ibge_names, without_sheet

NAMES = {"1": "Com Ficha", "2": "Vizinha", "3": "Incompleta", "4": "Holambra"}
LOCALIZABLE = pd.DataFrame(
    {
        "municipio_ibge": ["1", "2", "3"],
        "trechos": [10, 5, 7],
        "passa": [True, True, False],
        "distribuidoras": ["x", "x,y", "y"],
    }
)


def test_reason_follows_the_d049_measure() -> None:
    out = without_sheet(NAMES, {"1"}, LOCALIZABLE)
    assert out == [
        {
            "codigo": "2",
            "nome": "Vizinha",
            "distribuidoras": ["x", "y"],
            "motivo": "atendida_por_vizinhos",
        },
        {
            "codigo": "3",
            "nome": "Incompleta",
            "distribuidoras": ["y"],
            "motivo": "dados_incompletos",
        },
        {"codigo": "4", "nome": "Holambra", "distribuidoras": [], "motivo": "sem_registros"},
    ]


def test_a_city_with_zero_trechos_has_no_records() -> None:
    loc = pd.DataFrame(
        {"municipio_ibge": ["2"], "trechos": [0], "passa": [False], "distribuidoras": [None]}
    )
    out = without_sheet({"2": "B"}, set(), loc)
    assert out[0]["motivo"] == "sem_registros" and out[0]["distribuidoras"] == []


def test_a_sheet_outside_the_ibge_list_is_an_error() -> None:
    with pytest.raises(DataSchemaError, match="9"):
        without_sheet(NAMES, {"1", "9"}, LOCALIZABLE)


def test_ibge_names_reads_the_ibge_file(tmp_path: Path) -> None:
    path = tmp_path / "m.json"
    path.write_text(json.dumps([{"id": 3550308, "nome": "São Paulo"}]), encoding="utf-8")
    assert ibge_names(path) == {"3550308": "São Paulo"}
