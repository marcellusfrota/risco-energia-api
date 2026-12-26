"""Travas entre a publicação que está no ar e a nova (D-066): ninguém olha antes de publicar."""

import copy
from datetime import date
from typing import Any

import pytest

from risco_energia_ce.product.release_checks import release_problems

TODAY = date(2026, 12, 29)


def _data(**forecast: str) -> dict[str, Any]:
    windows = {"dados_ate": "2026-10-31", "semana_inicio": "2027-01-04", "mes_inicio": "2027-01-01"}
    return {
        "previsao": {**windows, **forecast},
        "municipios": [
            {"codigo": "2300101", "nome": "Abaiara"},
            {"codigo": "2304400", "nome": "Fortaleza"},
        ],
        "distribuidoras": [{"codigo": "enel_ce", "nome": "Enel CE"}],
    }


@pytest.mark.parametrize("data_until", ["2026-10-31", "2026-11-30"])
def test_same_or_newer_data_passes(data_until: str) -> None:
    assert release_problems(_data(), _data(dados_ate=data_until), TODAY) == ()


def test_data_until_never_goes_back() -> None:
    (problem,) = release_problems(_data(), _data(dados_ate="2026-10-30"), TODAY)
    assert "30/10/2026" in problem
    assert "31/10/2026" in problem


def test_a_lost_city_is_named() -> None:
    new = _data()
    del new["municipios"][1]
    (problem,) = release_problems(_data(), new, TODAY)
    assert "Fortaleza" in problem
    assert "Abaiara" not in problem


def test_a_city_swapped_for_another_is_still_a_loss() -> None:
    new = _data()
    new["municipios"][1] = {"codigo": "2303808", "nome": "Cedro"}
    (problem,) = release_problems(_data(), new, TODAY)
    assert "Fortaleza" in problem


def test_many_lost_cities_are_counted() -> None:
    previous = _data()
    previous["municipios"] = [{"codigo": str(i), "nome": f"Cidade {i:02}"} for i in range(30)]
    new = copy.deepcopy(previous)
    new["municipios"] = []
    (problem,) = release_problems(previous, new, TODAY)
    assert problem.startswith("30 cidades")
    assert "Cidade 00" in problem
    assert "e mais 25" in problem


def test_a_lost_distributor_is_named() -> None:
    new = _data()
    new["distribuidoras"] = []
    (problem,) = release_problems(_data(), new, TODAY)
    assert "Enel CE" in problem


def test_a_new_city_passes() -> None:
    new = _data()
    new["municipios"].append({"codigo": "2303808", "nome": "Cedro"})
    assert release_problems(_data(), new, TODAY) == ()


@pytest.mark.parametrize(
    ("forecast", "word"),
    [({"semana_inicio": "2026-12-28"}, "semana"), ({"mes_inicio": "2027-02-01"}, "mês")],
)
def test_windows_must_be_those_of_today(forecast: dict[str, str], word: str) -> None:
    (problem,) = release_problems(_data(), _data(**forecast), TODAY)
    assert word in problem


def test_first_publication_only_checks_the_windows() -> None:
    assert release_problems(None, _data(), TODAY) == ()
    assert len(release_problems(None, _data(semana_inicio="2026-12-28"), TODAY)) == 1
