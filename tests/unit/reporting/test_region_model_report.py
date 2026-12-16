"""Relatórios do modelo de um estado: validação e holdout."""

from typing import Any

from risco_energia_ce.reporting.region_model_report import (
    render_region_holdout,
    render_region_validation,
)

MODELS = ("B0", "H1", "H2", "H3", "H4", "J1", "J1D")
KEYS = [
    f"{h}/{r}/{lab}"
    for h in ("semana", "mes")
    for r in ("operacional", "oraculo")
    for lab in ("y_k100", "y_k1000")
]


def metrics() -> dict[str, Any]:
    return {
        "janelas": 100,
        "positivas": 30,
        "prevalencia": 0.3,
        "brier": 0.2,
        "brier_ic95": (0.19, 0.21),
        "brier_skill_vs_B0": 0.1,
        "brier_dif_vs_B0_ic95": (-0.02, -0.01),
        "ece": 0.01,
        "roc_auc": 0.8,
        "pr_auc": 0.5,
        "media_prevista": 0.3,
        "calibracao": [{"n": 100, "prevista": 0.1, "observada": 0.12}],
    }


def compare() -> dict[str, Any]:
    return {
        "diferenca_brier": -0.001,
        "diferenca_brier_ic95": (-0.002, -0.0005),
        "diferenca_ece": 0.002,
        "regra_atendida": True,
    }


def payload() -> dict[str, Any]:
    section = {"por_mes": [], "validacao": {m: metrics() for m in MODELS}, "J1_vs_H4": compare()}
    counts = {
        "janelas": 10,
        "utilizaveis": 9,
        "publicadas": 6,
        "circuitos": 3,
        "circuitos_publicados": 2,
    }
    return {
        "gerado_em": "2026-12-16T00:00:00+00:00",
        "duracao_s": 3600,
        "meses_sem_dado": {"cpfl_piratininga": ["2022-06-01", "2024-10-01", "2026-09-01"]},
        "janelas": {h: counts for h in ("semana", "mes")},
        "meses": ["2026-06-01"],
        "universos": {
            u: {"resultados": dict.fromkeys(KEYS, section)} for u in ("publicado", "estado")
        },
        "por_distribuidora": {h: {"enel_sp": section} for h in ("semana", "mes")},
        "J1D_vs_J1": {h: compare() for h in ("semana", "mes")},
    }


def test_validation_report_shows_universes_variant_and_distributors() -> None:
    text = render_region_validation("São Paulo", payload())
    assert "O holdout (jul–set/2026) não foi avaliado" in text
    assert "Universo publicado" in text and "Estado inteiro" in text
    assert "cpfl_piratininga: 2022-06, 2024-10, 2026-09" in text
    assert "Regra: **atendida**" in text
    assert "| enel_sp |" in text


def test_holdout_report_shows_the_recommendation() -> None:
    p = payload()
    p.pop("gerado_em")
    p["avaliado_em"] = "2027-01-10T00:00:00+00:00"
    p["configuracao"] = {
        "modelos_produto": {"semana": "J1", "mes": "J1"},
        "aprovada_em": "2027-01-09",
        "decisao": "D-052",
    }
    p["gate"] = {
        "criterios": {"ece_max": {"semana": 0.03, "mes": 0.05}, "roc_auc_min": 0.7},
        "por_horizonte": {
            h: {
                "modelo": "J1",
                "criterios": {"ganho_sobre_B0": True, "calibracao": True, "separacao": True},
                "recomendacao": "GO",
            }
            for h in ("semana", "mes")
        },
        "recomendacao": "GO",
    }
    text = render_region_holdout("São Paulo", p)
    assert "**Recomendação técnica: GO.**" in text
    assert "D-052" in text and "| enel_sp |" in text
