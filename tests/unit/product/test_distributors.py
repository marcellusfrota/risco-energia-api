"""Notas por distribuidora a partir do holdout travado (D-053, D-054 §5.6)."""

from typing import Any

from risco_energia_ce.product.distributors import distributor_catalog, distributor_notes
from risco_energia_ce.regions import CE, SP


def _validation(**overrides: Any) -> dict[str, Any]:
    good = {
        "brier_skill_vs_B0": 0.1,
        "brier_dif_vs_B0_ic95": [-0.04, -0.02],
        "ece": 0.01,
        "roc_auc": 0.8,
    }
    return {"validacao": {"J1D": {**good, **overrides}}}


def _holdout(per_horizon: dict[str, dict[str, Any]]) -> dict[str, Any]:
    return {
        "configuracao": {"modelos_produto": {"semana": "J1D", "mes": "J1D"}},
        "gate": {
            "criterios": {
                "ece_max": {"semana": 0.03, "mes": 0.05},
                "roc_auc_min": 0.7,
                "ic_do_ganho_exigido_em": ["semana"],
            }
        },
        "por_distribuidora": per_horizon,
    }


def test_no_notes_when_every_criterion_passes() -> None:
    h = _holdout({"semana": {"x": _validation()}, "mes": {"x": _validation()}})
    assert distributor_notes(h, "x") == {"semana": [], "mes": []}


def test_each_failed_criterion_becomes_a_note_with_value_and_limit() -> None:
    h = _holdout(
        {
            "semana": {
                "x": _validation(
                    brier_skill_vs_B0=-0.01,
                    brier_dif_vs_B0_ic95=[-0.01, 0.002],
                    ece=0.0422,
                    roc_auc=0.6971,
                )
            },
            # No mês o IC não é exigido; a ECE vale até 0,05.
            "mes": {"x": _validation(brier_dif_vs_B0_ic95=[-0.01, 0.01], ece=0.0524)},
        }
    )
    notes = distributor_notes(h, "x")
    assert notes["semana"] == [
        {"criterio": "brier_skill", "valor": -0.01, "limite": 0.0},
        {"criterio": "ic_brier", "valor": 0.002, "limite": 0.0},
        {"criterio": "ece", "valor": 0.042, "limite": 0.03},
        {"criterio": "roc_auc", "valor": 0.697, "limite": 0.7},
    ]
    assert notes["mes"] == [{"criterio": "ece", "valor": 0.052, "limite": 0.05}]


def test_catalog_lists_every_distributor_in_region_order() -> None:
    per = {d.slug: _validation() for d in SP.distributors}
    catalog = distributor_catalog(SP, _holdout({"semana": per, "mes": per}))
    assert [c["codigo"] for c in catalog] == [d.slug for d in SP.distributors]
    assert catalog[0]["nome"] == "Enel SP"


def test_ce_catalog_has_no_notes() -> None:
    assert distributor_catalog(CE, None) == [
        {"codigo": "enel_ce", "nome": "Enel CE", "notas": {"semana": [], "mes": []}}
    ]
