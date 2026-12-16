"""Conferência antes de trocar o arquivo do estado (D-054 §5.7)."""

import copy
from typing import Any

import pytest

from risco_energia_ce.errors import PublicationError
from risco_energia_ce.product.publication_checks import check_state_data

IBGE = {"1", "2", "3"}


def _data() -> dict[str, Any]:
    return {
        "uf": {"sigla": "SP", "nome": "São Paulo"},
        "previsao": {"dados_ate": "2026-10-31"},
        "ficha": {
            "inicio": "2026-01-01",
            "fim_exclusivo": "2026-11-01",
            "meses": 9,
            "meses_fora": ["2026-09-01"],
        },
        "estado": {"chance_semana": 0.2, "chance_mes": 0.5},
        "municipios": [
            {
                "codigo": "1",
                "chance_semana": 0.1,
                "chance_mes": 0.4,
                "lista_circuitos": [{"codigo": "A", "chance_semana": 0.1, "chance_mes": None}],
            },
            {"codigo": "2", "chance_semana": None, "chance_mes": None, "lista_circuitos": []},
        ],
        "sem_ficha": [{"codigo": "3", "motivo": "sem_registros"}],
    }


def test_valid_data_passes() -> None:
    check_state_data(_data(), IBGE)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda d: d["sem_ficha"].clear(), "IBGE"),
        (lambda d: d["sem_ficha"].append({"codigo": "1", "motivo": "x"}), "repetid"),
        (lambda d: d["municipios"][0].update(chance_mes=1.2), "chance"),
        (lambda d: d["municipios"][0]["lista_circuitos"][0].update(chance_semana=-0.1), "chance"),
        (lambda d: d["estado"].update(chance_semana=2), "chance"),
        (lambda d: d["ficha"].update(fim_exclusivo="2026-12-01"), "dados até"),
        (lambda d: d["ficha"].update(meses=10), "meses"),
        (lambda d: d.pop("uf"), "uf"),
    ],
)
def test_inconsistent_data_is_refused(change: Any, message: str) -> None:
    data = copy.deepcopy(_data())
    change(data)
    with pytest.raises(PublicationError, match=message):
        check_state_data(data, IBGE)
