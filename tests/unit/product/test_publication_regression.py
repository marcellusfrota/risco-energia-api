import copy
from typing import Any

from risco_energia_ce.product.publication_regression import publication_differences
from risco_energia_ce.validation.regression import json_differences

BEFORE: dict[str, Any] = {
    "versao_esquema": 2,
    "gerado_em": "a",
    "dados": {"distribuidoras": [{"codigo": "x"}], "estado": {"horas": 1.0}},
}
AFTER: dict[str, Any] = {
    "versao_esquema": 3,
    "gerado_em": "b",
    "dados": {"distribuidoras": [{"codigo": "x", "pagina": {}}], "estado": {"horas": 1.0}},
}


def test_only_pages_and_version_may_change() -> None:
    before, after = copy.deepcopy(BEFORE), copy.deepcopy(AFTER)
    assert publication_differences(before, after) == []
    assert before == BEFORE and after == AFTER  # as entradas não mudam


def test_any_other_change_is_reported() -> None:
    after = copy.deepcopy(AFTER)
    after["dados"]["estado"]["horas"] = 1.1
    after["dados"]["distribuidoras"][0]["nome"] = "X"
    assert publication_differences(BEFORE, after) == [
        "$.dados.distribuidoras[0].nome",
        "$.dados.estado.horas",
    ]


def test_json_differences_tolerate_tiny_float_noise() -> None:
    different, tolerated = json_differences({"a": 1.0, "b": [1]}, {"a": 1.0 + 1e-12, "b": [2]})
    assert different == ["$.b[0]"] and len(tolerated) == 1
