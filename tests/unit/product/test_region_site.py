"""Montagem de SP: universo publicado, distribuidoras por cidade e campos do esquema 2."""

from datetime import date
from typing import Any

import pandas as pd

from risco_energia_ce.product.region_site import (
    finish_region_data,
    merge_missing,
    municipality_distributors,
    published_mapping,
)
from risco_energia_ce.regions import SP

CIRCUITS_MUNICIPALITY = pd.DataFrame(
    {
        "distribuidora": ["elektro", "cpfl_piratininga", "elektro"],
        "alimentador": ["MAI21", "MAI21", "X1"],
        "uc_total": [100, 300, 50],
        "municipio_ibge": ["3500105", "3500105", "3599999"],
    }
)


def test_published_mapping_keeps_passing_cities_with_qualified_keys() -> None:
    out = published_mapping(CIRCUITS_MUNICIPALITY, {"3500105"})
    assert list(out["alimentador"]) == ["cpfl_piratininga|MAI21", "elektro|MAI21"]
    assert set(out["municipio_ibge"]) == {"3500105"}


def test_distributors_of_a_city_follow_the_number_of_customers() -> None:
    c = CIRCUITS_MUNICIPALITY.rename(columns={"alimentador": "codigo"})
    assert municipality_distributors(c) == {
        "3500105": ["cpfl_piratininga", "elektro"],
        "3599999": ["elektro"],
    }


def test_merge_missing_unions_frozen_and_measured_months() -> None:
    frozen = {"cpfl_piratininga": (date(2022, 6, 1), date(2026, 9, 1))}
    measured = {"cpfl_piratininga": (date(2026, 9, 1),), "elektro": (date(2026, 10, 1),)}
    assert merge_missing(frozen, measured) == {
        "cpfl_piratininga": (date(2022, 6, 1), date(2026, 9, 1)),
        "elektro": (date(2026, 10, 1),),
    }


def test_finish_adds_state_fields_and_nulls_the_rainy_season() -> None:
    data: dict[str, Any] = {
        "quadra": None,
        "estado": {"frac_quadra_chuvosa": 0.4},
        "municipios": [
            {
                "codigo": "3500105",
                "frac_quadra_chuvosa": 0.3,
                "lista_circuitos": [{"codigo": "elektro|MAI21", "uc": 100}],
            },
        ],
    }
    names = {"3500105": "Adamantina", "3599999": "Outra"}
    localizable = pd.DataFrame(
        {
            "municipio_ibge": ["3599999"],
            "trechos": [4],
            "passa": [False],
            "distribuidoras": ["elektro"],
        }
    )
    out = finish_region_data(data, SP, None, {"3500105": ["elektro"]}, names, localizable)
    assert out["uf"] == {"sigla": "SP", "nome": "São Paulo"}
    assert out["estado"]["frac_quadra_chuvosa"] is None
    m = out["municipios"][0]
    assert m["frac_quadra_chuvosa"] is None and m["distribuidoras"] == ["elektro"]
    assert m["lista_circuitos"] == [{"codigo": "MAI21", "distribuidora": "elektro", "uc": 100}]
    assert out["sem_ficha"][0]["motivo"] == "dados_incompletos"
    assert [d["codigo"] for d in out["distribuidoras"]] == [d.slug for d in SP.distributors]
