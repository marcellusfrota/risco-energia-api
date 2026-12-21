from typing import Any

import pandas as pd

from risco_energia_ce.product.distributor_cities import cities_block, header_block

DATA: dict[str, Any] = {
    "municipios": [
        {"codigo": "A", "distribuidoras": ["x"]},
        {"codigo": "B", "distribuidoras": ["y", "x"]},
        {"codigo": "C", "distribuidoras": ["x"]},
    ],
    "sem_ficha": [
        {"codigo": "D", "motivo": "dados_incompletos", "distribuidoras": ["x"]},
        {"codigo": "E", "motivo": "dados_incompletos", "distribuidoras": ["y"]},
    ],
}


def _circuits(rows: list[tuple[str, str, int, float]]) -> pd.DataFrame:
    return pd.DataFrame(rows, columns=["distribuidora", "municipio_ibge", "uc_total", "uc_horas"])


BASE = [
    ("x", "A", 100, 200.0),
    ("x", "A", 50, 25.0),
    ("x", "B", 100, 50.0),
    ("y", "B", 400, 4000.0),
    ("x", "C", 0, 999.0),
    ("x", "Z", 100, 900.0),
]


def test_city_hours_ratio_band_and_shared_flag() -> None:
    r = cities_block(_circuits(BASE), "x", DATA, min_uc=50)
    assert r["media_horas"] == 1.1  # (200 + 25 + 50) / 250
    assert r["linhas"] == [
        {"codigo": "A", "horas": 1.5, "razao": 1.36, "faixa": "acima", "dividida": False},
        {"codigo": "B", "horas": 0.5, "razao": 0.45, "faixa": "abaixo", "dividida": True},
    ]
    assert r["sem_ficha"] == [{"codigo": "D", "motivo": "dados_incompletos"}]


def test_small_group_is_hidden_but_counts_in_the_mean() -> None:
    r = cities_block(_circuits([*BASE, ("x", "C", 30, 90.0)]), "x", DATA, min_uc=50)
    assert r["media_horas"] == 1.3  # (275 + 90) / 280
    assert r["linhas"][2] == {"codigo": "C", "oculto": True, "dividida": False}
    assert [line["codigo"] for line in r["linhas"]] == ["A", "B", "C"]


def test_band_limits_are_inclusive_in_the_middle() -> None:
    data = {"municipios": [{"codigo": c, "distribuidoras": ["x"]} for c in "PQR"], "sem_ficha": []}
    circuits = _circuits([("x", "P", 100, 80.0), ("x", "Q", 100, 125.0), ("x", "R", 100, 95.0)])
    r = cities_block(circuits, "x", data, min_uc=50)
    assert r["media_horas"] == 1.0
    assert [(line["codigo"], line["razao"], line["faixa"]) for line in r["linhas"]] == [
        ("P", 0.8, "perto"),
        ("Q", 1.25, "perto"),
        ("R", 0.95, "perto"),
    ]


def test_without_circuits_the_mean_is_none() -> None:
    r = cities_block(_circuits([("y", "B", 400, 4000.0)]), "x", DATA, min_uc=50)
    assert r == {
        "media_horas": None,
        "linhas": [],
        "sem_ficha": [{"codigo": "D", "motivo": "dados_incompletos"}],
    }


def test_header_counts() -> None:
    net = pd.DataFrame({"CTMT": ["a", "b", "c"], "uc_total": [10, 20, 0]})
    assert header_block(net, "x", DATA) == {
        "circuitos": 3,
        "consumidores": 30,
        "cidades_com_ficha": 3,
        "cidades_sem_ficha": 1,
        "cidades_divididas": 1,
    }
