"""Distribuidoras de um estado e as notas do teste final (D-053, D-054 §5.6).

Uma nota existe quando a distribuidora, medida sozinha no holdout travado, não cumpre um
critério do gate naquele horizonte. Fonte: `por_distribuidora.<horizonte>.<distribuidora>
.validacao.<modelo do produto>` de `reports/sp_f1_holdout.json`, sobre o universo publicado.
Nada é digitado à mão: o texto da nota fica no front, com o código, o valor e o limite.
"""

from collections.abc import Mapping
from typing import Any

from risco_energia_ce.regions import Region

HORIZONS = ("semana", "mes")


def _check(criterion: str, value: float, limit: float, within: bool) -> dict[str, Any]:
    return {
        "criterio": criterion,
        "valor": round(float(value), 3),
        "limite": limit,
        "dentro": bool(within),
    }


def gate_checks(
    v: Mapping[str, Any], criteria: Mapping[str, Any], horizon: str
) -> list[dict[str, Any]]:
    """Cada critério do gate num horizonte, com o valor, o limite e se está dentro.

    Na ordem do gate: ganho sobre B0, IC do ganho (só onde é exigido), calibração e separação.
    """
    ece_max = criteria["ece_max"][horizon]
    auc_min = criteria["roc_auc_min"]
    checks = [_check("brier_skill", v["brier_skill_vs_B0"], 0.0, v["brier_skill_vs_B0"] > 0)]
    if horizon in criteria["ic_do_ganho_exigido_em"]:
        upper = v["brier_dif_vs_B0_ic95"][1]
        checks.append(_check("ic_brier", upper, 0.0, upper < 0))
    checks.append(_check("ece", v["ece"], ece_max, v["ece"] <= ece_max))
    checks.append(_check("roc_auc", v["roc_auc"], auc_min, v["roc_auc"] >= auc_min))
    return checks


def distributor_notes(holdout: Mapping[str, Any], slug: str) -> dict[str, list[dict[str, Any]]]:
    """Critérios do gate que a distribuidora não cumpre, por horizonte, na ordem do gate."""
    criteria = holdout["gate"]["criterios"]
    out: dict[str, list[dict[str, Any]]] = {}
    for horizon in HORIZONS:
        model = holdout["configuracao"]["modelos_produto"][horizon]
        v = holdout["por_distribuidora"][horizon][slug]["validacao"][model]
        out[horizon] = [
            {"criterio": c["criterio"], "valor": c["valor"], "limite": c["limite"]}
            for c in gate_checks(v, criteria, horizon)
            if not c["dentro"]
        ]
    return out


def distributor_catalog(region: Region, holdout: Mapping[str, Any] | None) -> list[dict[str, Any]]:
    """Código, nome curto e notas de cada distribuidora; sem holdout, sem notas."""
    return [
        {
            "codigo": d.slug,
            "nome": d.public_name,
            "notas": distributor_notes(holdout, d.slug)
            if holdout is not None
            else {h: [] for h in HORIZONS},
        }
        for d in region.distributors
    ]
