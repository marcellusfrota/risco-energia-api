from typing import Any

from risco_energia_ce.product.distributor_model import (
    distributor_validations,
    model_block,
    state_validations,
)
from risco_energia_ce.product.distributors import distributor_notes, gate_checks

CRIT: dict[str, Any] = {
    "ece_max": {"semana": 0.03, "mes": 0.05},
    "roc_auc_min": 0.7,
    "ic_do_ganho_exigido_em": ["semana"],
}
GOOD = {
    "brier_skill_vs_B0": 0.21599,
    "brier_dif_vs_B0_ic95": [-0.0558, -0.0457],
    "ece": 0.01597,
    "roc_auc": 0.7694,
}


def test_limits_are_inclusive_where_the_gate_says_so() -> None:
    v = {
        "brier_skill_vs_B0": 0.0,
        "brier_dif_vs_B0_ic95": [-0.01, 0.0],
        "ece": 0.03,
        "roc_auc": 0.7,
    }
    got = {c["criterio"]: c["dentro"] for c in gate_checks(v, CRIT, "semana")}
    assert got == {"brier_skill": False, "ic_brier": False, "ece": True, "roc_auc": True}
    assert [c["criterio"] for c in gate_checks(v, CRIT, "mes")] == ["brier_skill", "ece", "roc_auc"]


def test_checks_carry_the_rounded_value_and_the_limit() -> None:
    assert gate_checks(GOOD, CRIT, "semana") == [
        {"criterio": "brier_skill", "valor": 0.216, "limite": 0.0, "dentro": True},
        {"criterio": "ic_brier", "valor": -0.046, "limite": 0.0, "dentro": True},
        {"criterio": "ece", "valor": 0.016, "limite": 0.03, "dentro": True},
        {"criterio": "roc_auc", "valor": 0.769, "limite": 0.7, "dentro": True},
    ]


def _sp_holdout() -> dict[str, Any]:
    def validation(**overrides: Any) -> dict[str, Any]:
        return {"validacao": {"J1D": {**GOOD, **overrides}}}

    return {
        "configuracao": {"modelos_produto": {"semana": "J1D", "mes": "J1D"}},
        "gate": {"criterios": CRIT},
        "por_distribuidora": {
            "semana": {"x": validation(), "y": validation()},
            "mes": {"x": validation(ece=0.0612), "y": validation()},
        },
    }


def _ce_holdout() -> dict[str, Any]:
    return {
        "configuracao": {"modelos_produto": {"semana": "J1", "mes": "J1"}},
        "gate": {"criterios": CRIT},
        "horizontes": {
            "resultados": {
                "semana/operacional/y_k100": {"validacao": {"J1": GOOD, "B0": {}}},
                "mes/operacional/y_k100": {"validacao": {"J1": {**GOOD, "roc_auc": 0.65}}},
                "mes/operacional/y_k1000": {"validacao": {"J1": {}}},
            }
        },
    }


def test_notes_are_unchanged() -> None:
    assert distributor_notes(_sp_holdout(), "x") == {
        "semana": [],
        "mes": [{"criterio": "ece", "valor": 0.061, "limite": 0.05}],
    }


def test_model_block_for_the_state_and_for_a_distributor() -> None:
    ce = _ce_holdout()
    block = model_block(ce, state_validations(ce))
    assert list(block) == ["semana", "mes"]
    assert block["semana"]["modelo"] == "J1"
    assert all(c["dentro"] for c in block["semana"]["criterios"])
    assert block["mes"]["criterios"][-1] == {
        "criterio": "roc_auc",
        "valor": 0.65,
        "limite": 0.7,
        "dentro": False,
    }

    sp = _sp_holdout()
    x = model_block(sp, distributor_validations(sp, "x"))
    assert x["mes"]["modelo"] == "J1D"
    assert x["mes"]["criterios"][0]["criterio"] == "brier_skill"
    assert [c["criterio"] for c in x["mes"]["criterios"] if not c["dentro"]] == ["ece"]
