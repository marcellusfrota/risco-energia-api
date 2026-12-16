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


def _note(criterion: str, value: float, limit: float) -> dict[str, Any]:
    return {"criterio": criterion, "valor": round(float(value), 3), "limite": limit}


def distributor_notes(holdout: Mapping[str, Any], slug: str) -> dict[str, list[dict[str, Any]]]:
    """Critérios do gate que a distribuidora não cumpre, por horizonte, na ordem do gate."""
    criteria = holdout["gate"]["criterios"]
    out: dict[str, list[dict[str, Any]]] = {}
    for horizon in HORIZONS:
        model = holdout["configuracao"]["modelos_produto"][horizon]
        v = holdout["por_distribuidora"][horizon][slug]["validacao"][model]
        notes = []
        if v["brier_skill_vs_B0"] <= 0:
            notes.append(_note("brier_skill", v["brier_skill_vs_B0"], 0.0))
        if horizon in criteria["ic_do_ganho_exigido_em"] and v["brier_dif_vs_B0_ic95"][1] >= 0:
            notes.append(_note("ic_brier", v["brier_dif_vs_B0_ic95"][1], 0.0))
        if v["ece"] > criteria["ece_max"][horizon]:
            notes.append(_note("ece", v["ece"], criteria["ece_max"][horizon]))
        if v["roc_auc"] < criteria["roc_auc_min"]:
            notes.append(_note("roc_auc", v["roc_auc"], criteria["roc_auc_min"]))
        out[horizon] = notes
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
