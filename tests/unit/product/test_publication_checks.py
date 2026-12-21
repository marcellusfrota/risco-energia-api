"""Conferência antes de trocar o arquivo do estado (D-054 §5.7)."""

import copy
from typing import Any

import pytest

from risco_energia_ce.errors import PublicationError
from risco_energia_ce.product.publication_checks import check_state_data

IBGE = {"1", "2", "3"}


SHARES = {
    "sem_expurgo": 0.3333,
    "dia_critico": 0.3333,
    "emergencia": 0.3334,
    "origem_externa": 0.0,
    "outros": 0.0,
}


def _page() -> dict[str, Any]:
    """Página mínima válida da distribuidora `x` (esquema 3)."""
    return {
        "cabecalho": {
            "circuitos": 1,
            "consumidores": 10,
            "cidades_com_ficha": 2,
            "cidades_sem_ficha": 1,
            "cidades_divididas": 0,
        },
        "serie": {
            "anos": [
                {"ano": 2024, "meses_sem_dado": ["2024-06-01"], "expurgo": dict(SHARES)},
                {"ano": 2025, "meses_sem_dado": [], "expurgo": None},
            ],
            "recente": {
                "ano": 2026,
                "rotulo": "janeiro a outubro",
                "meses_fora": [9],
                "atual": {"expurgo": dict(SHARES)},
                "anterior": {"ano": 2025, "expurgo": dict(SHARES)},
            },
        },
        "carater": {
            "periodo": "janeiro a outubro de 2026",
            "duracao": None,
            "piores_dias": None,
            "programadas": None,
            "hora_inicio": [0.5, 0.5] + [0.0] * 22,
        },
        "cidades": {
            "media_horas": 1.0,
            "linhas": [
                {"codigo": "1", "horas": 1.0, "razao": 1.0, "faixa": "perto", "dividida": False},
                {"codigo": "2", "oculto": True, "dividida": False},
            ],
            "sem_ficha": [{"codigo": "3", "motivo": "sem_registros"}],
        },
        "dados": {"dados_ate": "2026-10-31", "meses_sem_dado": ["2024-06-01", "2026-09-01"]},
        "modelo": {},
    }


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
                "distribuidoras": ["x"],
                "chance_semana": 0.1,
                "chance_mes": 0.4,
                "lista_circuitos": [{"codigo": "A", "chance_semana": 0.1, "chance_mes": None}],
            },
            {
                "codigo": "2",
                "distribuidoras": ["x"],
                "chance_semana": None,
                "chance_mes": None,
                "lista_circuitos": [],
            },
        ],
        "sem_ficha": [{"codigo": "3", "motivo": "sem_registros", "distribuidoras": ["x"]}],
        "distribuidoras": [
            {"codigo": "x", "nome": "X", "notas": {"semana": [], "mes": []}, "pagina": _page()}
        ],
    }


def _p(d: dict[str, Any]) -> dict[str, Any]:
    page: dict[str, Any] = d["distribuidoras"][0]["pagina"]
    return page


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
        (lambda d: d.pop("distribuidoras"), "distribuidoras"),
        (lambda d: d["distribuidoras"][0].pop("pagina"), "pagina"),
        (lambda d: _p(d).pop("modelo"), "pagina"),
        (lambda d: _p(d)["serie"]["anos"].reverse(), "anos"),
        (lambda d: _p(d)["serie"]["anos"][1].update(ano=2026), "anos"),
        (lambda d: _p(d)["serie"]["anos"][0]["meses_sem_dado"].clear(), "marcado"),
        (lambda d: _p(d)["serie"]["recente"].update(meses_fora=[]), "marcado"),
        (lambda d: _p(d)["serie"]["anos"][0]["expurgo"].update(sem_expurgo=0.2333), "somam"),
        (lambda d: _p(d)["serie"]["recente"]["atual"]["expurgo"].update(outros=0.1), "somam"),
        (lambda d: _p(d)["carater"]["hora_inicio"].__setitem__(0, 0.6), "somam"),
        (lambda d: _p(d)["carater"].update(hora_inicio=[0.5, 0.5]), "24"),
        (
            lambda d: _p(d)["cidades"]["linhas"].append(
                {"codigo": "9", "oculto": True, "dividida": False}
            ),
            "cidade",
        ),
        (
            lambda d: _p(d)["cidades"]["sem_ficha"].append({"codigo": "1", "motivo": "x"}),
            "sem ficha",
        ),
    ],
)
def test_inconsistent_data_is_refused(change: Any, message: str) -> None:
    data = copy.deepcopy(_data())
    change(data)
    with pytest.raises(PublicationError, match=message):
        check_state_data(data, IBGE)


def test_page_messages_name_the_distributor() -> None:
    data = copy.deepcopy(_data())
    _p(data)["carater"]["hora_inicio"][0] = 0.6
    with pytest.raises(PublicationError, match="x"):
        check_state_data(data, IBGE)


def test_null_shares_are_skipped() -> None:
    data = copy.deepcopy(_data())
    _p(data)["carater"]["hora_inicio"] = None
    _p(data)["serie"]["recente"] = None
    _p(data)["dados"]["meses_sem_dado"] = ["2024-06-01"]
    check_state_data(data, IBGE)
