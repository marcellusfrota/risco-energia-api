"""CE no esquema 2 (D-054 §5.6): só campos novos; os números ficam iguais."""

import copy
from typing import Any

import pandas as pd

from risco_energia_ce.product.ce_state import ce_state_data

DATA: dict[str, Any] = {
    "ficha": {
        "inicio": "2025-10-01",
        "fim_exclusivo": "2026-10-01",
        "rotulo": "x",
        "retido_rotulo": None,
    },
    "quadra": {"ano": 2027},
    "estado": {"horas": 16.0},
    "municipios": [
        {
            "codigo": "2304400",
            "nome": "Fortaleza",
            "horas": 10.5,
            "lista_circuitos": [
                {"codigo": "01C1", "horas": 9.1},
                {"codigo": "01C2", "oculto": True},
            ],
        },
    ],
}
NAMES = {"2304400": "Fortaleza", "2300101": "Abaiara"}
LOCALIZABLE = pd.DataFrame(
    {
        "municipio_ibge": ["2304400", "2300101"],
        "trechos": [9, 3],
        "passa": [True, True],
        "distribuidoras": ["enel_ce", "enel_ce"],
    }
)


def test_new_fields() -> None:
    out = ce_state_data(DATA, NAMES, LOCALIZABLE)
    assert out["uf"] == {"sigla": "CE", "nome": "Ceará"}
    assert out["ficha"]["meses"] == 12
    assert out["ficha"]["meses_fora"] == [] and out["ficha"]["meses_fora_rotulo"] is None
    assert out["distribuidoras"] == [
        {"codigo": "enel_ce", "nome": "Enel CE", "notas": {"semana": [], "mes": []}}
    ]
    assert out["municipios"][0]["distribuidoras"] == ["enel_ce"]
    assert {c["distribuidora"] for c in out["municipios"][0]["lista_circuitos"]} == {"enel_ce"}
    assert out["sem_ficha"] == [
        {
            "codigo": "2300101",
            "nome": "Abaiara",
            "distribuidoras": ["enel_ce"],
            "motivo": "atendida_por_vizinhos",
        }
    ]


def test_existing_values_do_not_change_and_input_is_not_mutated() -> None:
    before = copy.deepcopy(DATA)
    out = ce_state_data(DATA, NAMES, LOCALIZABLE)
    assert before == DATA
    for key in ("quadra", "estado"):
        assert out[key] == DATA[key]
    old, new = DATA["municipios"][0], out["municipios"][0]
    assert {k: new[k] for k in old if k != "lista_circuitos"} == {
        k: v for k, v in old.items() if k != "lista_circuitos"
    }
    for c_old, c_new in zip(old["lista_circuitos"], new["lista_circuitos"], strict=True):
        assert {k: c_new[k] for k in c_old} == c_old
    assert {k: out["ficha"][k] for k in DATA["ficha"]} == DATA["ficha"]
