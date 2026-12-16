"""Relatórios do modelo de um estado: validação (jan–jun/2026) e holdout (jul–set/2026).

As seções por horizonte, regime e rótulo reaproveitam as do Ceará (`result_sections`); aqui
ficam o resumo do gate, os universos (D-049), a variante J1D e o recorte por distribuidora.
"""

from collections.abc import Mapping
from typing import Any

from risco_energia_ce.modeling.holdout import GATE_ECE_MAX, GATE_ROC_AUC_MIN, PRIMARY_KEY
from risco_energia_ce.reporting.fmt import dec, frac, n
from risco_energia_ce.reporting.horizons_report import HORIZON_NAMES, NAMES, result_sections

UNIVERSE_NAMES = {
    "publicado": "Universo publicado: circuitos dos municípios com ficha própria (D-049)",
    "estado": "Estado inteiro (informação; não decide o gate)",
}
MODEL_NAMES = {**NAMES, "J1D": "J1 com indicadores da distribuidora (variante pré-registrada)"}
SUMMARY_MODELS = ("B0", "H4", "J1", "J1D")
CHECK_NAMES = {
    "ganho_sobre_B0": "ganho sobre a prevalência (B0)",
    "calibracao": "calibração",
    "separacao": "separação dos circuitos",
}
TABLE_HEAD = [
    "| Modelo | Janelas com interrupção | Brier skill vs B0 | ECE | ROC-AUC |",
    "|---|---|---|---|---|",
]


def _row(name: str, x: Mapping[str, Any]) -> str:
    return (
        f"| {name} | {frac(x['positivas'], x['janelas'])} | {dec(x['brier_skill_vs_B0'], 3)} "
        f"| {dec(x['ece'], 4)} | {dec(x['roc_auc'], 3)} |"
    )


def _windows_lines(payload: Mapping[str, Any]) -> list[str]:
    lines = [
        "| Horizonte | Janelas | Utilizáveis | Publicadas | Circuitos | Circuitos publicados |",
        "|---|---|---|---|---|---|",
    ]
    for h, c in payload["janelas"].items():
        lines.append(
            f"| {HORIZON_NAMES[h]} | {n(c['janelas'])} | {n(c['utilizaveis'])} | "
            f"{n(c['publicadas'])} | {n(c['circuitos'])} | {n(c['circuitos_publicados'])} |"
        )
    return lines


def _missing_line(payload: Mapping[str, Any]) -> str:
    gaps = payload["meses_sem_dado"]
    if not gaps:
        return "Meses sem dado: nenhum."
    parts = [f"{slug}: {', '.join(m[:7] for m in months)}" for slug, months in gaps.items()]
    return (
        "Meses sem dado (menos de 10% da mediana do ano, D-051), fora do treino e da "
        "avaliação, com as janelas cujo histórico ou período os toca: " + "; ".join(parts) + "."
    )


def _summary_lines(payload: Mapping[str, Any]) -> list[str]:
    lines: list[str] = []
    for h in HORIZON_NAMES:
        v = payload["universos"]["publicado"]["resultados"][PRIMARY_KEY.format(horizon=h)]
        lines += [
            "",
            f"**{HORIZON_NAMES[h]}** (limites do gate SP-F1: ganho sobre B0; ECE até "
            f"{dec(GATE_ECE_MAX[h], 2)}; ROC-AUC de {dec(GATE_ROC_AUC_MIN, 2)} ou mais):",
            "",
            *TABLE_HEAD,
            *(_row(m, v["validacao"][m]) for m in SUMMARY_MODELS if m in v["validacao"]),
        ]
    return lines


def _variant_lines(payload: Mapping[str, Any]) -> list[str]:
    if not payload.get("J1D_vs_J1"):
        return []
    lines = [
        "",
        "## Variante J1D (pré-registrada, D-051)",
        "",
        "J1D substitui J1 num horizonte só se, no universo publicado, o Brier for menor com o "
        "intervalo de 95% da diferença pareada inteiro abaixo de zero e o ECE não passar o do "
        "J1 em mais de 0,01 (regra do §6.1 do benchmark).",
        "",
    ]
    for h, c in payload["J1D_vs_J1"].items():
        low, high = c["diferenca_brier_ic95"]
        verdict = "atendida" if c["regra_atendida"] else "não atendida"
        lines.append(
            f"- {HORIZON_NAMES[h]}: diferença de Brier {dec(c['diferenca_brier'], 5)} "
            f"[IC 95% {dec(low, 5)}; {dec(high, 5)}]; diferença de ECE "
            f"{dec(c['diferenca_ece'], 4)}. Regra: **{verdict}**."
        )
    return lines


def _distributor_lines(payload: Mapping[str, Any], models: Mapping[str, str]) -> list[str]:
    lines = ["", "## Por distribuidora (universo publicado, `y_k100`, operacional)", ""]
    for h, per in payload["por_distribuidora"].items():
        lines += [
            f"**{HORIZON_NAMES[h]}**, modelo {models[h]}:",
            "",
            "| Distribuidora | Janelas com interrupção | Brier skill vs B0 | ECE | ROC-AUC |",
            "|---|---|---|---|---|",
            *(_row(slug, sec["validacao"][models[h]]) for slug, sec in per.items()),
            "",
        ]
    return lines


def _universe_sections(payload: Mapping[str, Any]) -> list[str]:
    lines: list[str] = []
    for universe, title in UNIVERSE_NAMES.items():
        lines += [
            "",
            f"## {title}",
            *result_sections(payload["universos"][universe]["resultados"], heading="###"),
        ]
    return lines


def render_region_validation(state_name: str, payload: Mapping[str, Any]) -> str:
    present = payload["universos"]["publicado"]["resultados"]
    shown = {m for res in present.values() for m in res["validacao"]}
    lines = [
        f"# {state_name}: validação do modelo (jan–jun/2026)",
        "",
        f"Gerado por `risco model validate` em {payload['gerado_em']} "
        f"({n(payload['duracao_s'])} s). Receita do Ceará (`docs/fase1_benchmark.md` §6.1), "
        "treinada com as janelas utilizáveis de todas as distribuidoras. **O holdout "
        "(jul–set/2026) não foi avaliado**; janelas que encostam em julho ficam de fora.",
        "",
        "| Modelo | Probabilidade |",
        "|---|---|",
        *(f"| {k} | {v} |" for k, v in MODEL_NAMES.items() if k in shown),
        "",
        *_windows_lines(payload),
        "",
        _missing_line(payload),
        "",
        "## Resumo: `y_k100`, regime operacional, universo publicado",
        *_summary_lines(payload),
        *_variant_lines(payload),
        *_distributor_lines(payload, {"semana": "J1", "mes": "J1"}),
        *_universe_sections(payload),
        "",
    ]
    return "\n".join(lines)


def render_region_holdout(state_name: str, payload: Mapping[str, Any]) -> str:
    gate, cfg = payload["gate"], payload["configuracao"]
    crit = gate["criterios"]
    lines = [
        f"# {state_name}: holdout (jul–set/2026) e gate SP-F1",
        "",
        f"Avaliação **única**, feita em {payload['avaliado_em']} por `risco model holdout`, "
        f"com a configuração congelada ({cfg['decisao']}, aprovada em {cfg['aprovada_em']}). "
        "Rótulo principal (`y_k100`), regime operacional, universo publicado (D-049).",
        "",
        f"**Recomendação técnica: {gate['recomendacao']}.** A decisão do gate é do usuário.",
        "",
        "| Horizonte | Modelo | Janelas | Brier skill vs B0 | Diferença de Brier vs B0 "
        "[IC 95%] | ECE (limite) | ROC-AUC (mínimo) | Recomendação |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for horizon, g in gate["por_horizonte"].items():
        res = payload["universos"]["publicado"]["resultados"][PRIMARY_KEY.format(horizon=horizon)]
        x = res["validacao"][g["modelo"]]
        low, high = x["brier_dif_vs_B0_ic95"]
        lines.append(
            f"| {HORIZON_NAMES[horizon]} | {g['modelo']} | "
            f"{frac(x['positivas'], x['janelas'])} | {dec(x['brier_skill_vs_B0'], 3)} | "
            f"[{dec(low, 4)}; {dec(high, 4)}] | {dec(x['ece'], 4)} "
            f"({dec(crit['ece_max'][horizon], 2)}) | {dec(x['roc_auc'], 3)} "
            f"({dec(crit['roc_auc_min'], 2)}) | {g['recomendacao']} |"
        )
    lines += ["", "Critérios por horizonte:", ""]
    for horizon, g in gate["por_horizonte"].items():
        ok = [f"{CHECK_NAMES[c]}: {'sim' if v else 'não'}" for c, v in g["criterios"].items()]
        lines.append(f"- {HORIZON_NAMES[horizon]}: " + "; ".join(ok) + ".")
    lines += [
        "",
        "Regra (fixada antes da avaliação, a mesma do gate F1 do Ceará): GO se os três "
        "critérios passarem nos dois horizontes; CONDITIONAL se só a calibração falhar; NO-GO "
        "se faltar ganho ou separação. No mês, o intervalo do ganho não é exigido (3 grupos no "
        "bootstrap).",
        "",
        *_windows_lines(payload),
        "",
        _missing_line(payload),
        *_distributor_lines(payload, cfg["modelos_produto"]),
        *_universe_sections(payload),
        "",
        "Limitação: o resultado vale para jul–set/2026 e não generaliza o ano.",
        "",
    ]
    return "\n".join(lines)
