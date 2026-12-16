"""Chave distribuidora|código (13 códigos se repetem entre distribuidoras de SP)."""

import pytest

from risco_energia_ce.product.circuit_keys import qualify, split_circuit_rows, split_key


def test_round_trip() -> None:
    key = qualify("elektro", "MAI21")
    assert key == "elektro|MAI21"
    assert split_key(key) == ("elektro", "MAI21")


def test_a_key_without_distributor_is_an_error() -> None:
    with pytest.raises(ValueError, match="MAI21"):
        split_key("MAI21")


def test_circuit_rows_get_code_and_distributor() -> None:
    rows = [
        {"codigo": "elektro|MAI21", "uc": 10},
        {"codigo": "cpfl_piratininga|MAI21", "oculto": True},
    ]
    assert split_circuit_rows(rows) == [
        {"codigo": "MAI21", "distribuidora": "elektro", "uc": 10},
        {"codigo": "MAI21", "distribuidora": "cpfl_piratininga", "oculto": True},
    ]
