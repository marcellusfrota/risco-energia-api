"""Relatório do gate SP-0 em markdown (desenho §5, saída)."""

from typing import Any

from risco_energia_ce.reporting.fmt import n, share


def _prevalence_rows(payload: dict[str, Any]) -> list[str]:
    rows = ["| Unidade | Dia | Semana | Mês |", "|---|---|---|---|"]
    items = [
        ("Estado", payload["prevalencia"]["estado"]),
        ("Ceará", payload["prevalencia"]["ceara"]),
    ]
    items += sorted(payload["prevalencia"].get("por_distribuidora", {}).items())
    for name, item in items:
        cells = [
            share(item["janelas"].get(h, {}).get("prevalencia"), 1)
            for h in ("dia", "semana", "mes")
        ]
        rows.append(f"| {name} | " + " | ".join(cells) + " |")
    return rows


def render_region_audit(payload: dict[str, Any]) -> str:
    rec = payload["recomendacao"]
    lines = [
        f"# Fase 2: viabilidade de {payload['estado']} (gate SP-0)",
        "",
        f"Gerado em {payload['gerado_em']}. Decisão do usuário (D-045). Estimativas sobre dados "
        "públicos da ANEEL e do IBGE; nenhuma relação com as distribuidoras.",
        "",
        "## 1. Recomendação",
        "",
        f"Recomendação para o estado: **{rec['estado']}**.",
        *(f"- {m}" for m in rec["motivos"]),
        "",
        "## 2. Critérios",
        "",
        "Os mesmos limiares e fórmulas do Ceará (`reports/f0_5_granularidade.md` §1):",
        "- circuito (2025–2026): 99% ou mais dos trechos com um único circuito e 99% ou mais "
        "com geometria; abaixo disso, NO-GO;",
        "- município (2026): 99% ou mais com código IBGE válido e 95% ou mais de acerto do "
        "município dominante; abaixo disso, CONDITIONAL;",
        "- proposta: o rótulo informa pouco se mais da metade dos circuitos é positiva em "
        "90% ou mais das semanas (CONDITIONAL).",
        "",
        "## 3. Por distribuidora",
        "",
        "| Distribuidora | Localizáveis | Com geometria | Código IBGE válido | "
        "Acerto do município | Quase sempre positivos (semana) | Recomendação | Motivos |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for g in payload["distribuidoras"]:
        lines.append(
            f"| {g['slug']} | {share(g['localizable'], 1)} | {share(g['with_geometry'], 1)} | "
            f"{share(g['municipality_code_valid'], 1)} | "
            f"{share(g['municipality_accuracy'], 1)} | "
            f"{share(g['weekly_label_almost_always'], 1)} | {g['recommendation']} | "
            f"{'; '.join(g['reasons']) or '—'} |"
        )
    lines += [
        "",
        "## 4. Interrupções e publicação",
        "",
        "| Distribuidora | Trechos 2018–2026 | Último mês publicado (2026) | Atraso (dias) |",
        "|---|---|---|---|",
    ]
    for slug, item in sorted(payload["interrupcoes"].items()):
        lines.append(
            f"| {slug} | {n(item['trechos_total'])} | {item['ultimo_mes_com_volume']} | "
            f"{n(item['atraso_dias'])} |"
        )
    lines += ["", "## 5. Rótulo (2025, k = 100)", "", *_prevalence_rows(payload), ""]
    lines += ["## 6. Municípios", ""]
    for name, cov in payload["cobertura"].items():
        classes = ", ".join(f"{k}: {n(v)}" for k, v in cov["por_classe"].items())
        lines.append(f"- {name}: {n(cov['municipios'])} municípios; {classes}.")
    lines += [
        "",
        "## 7. Disco",
        "",
        *(f"- {k}: {n(v)} bytes" for k, v in payload["disco"].items()),
        "",
        "## 8. Reprodução",
        "",
        "`risco audit interruptions --state sp`, `prevalence`, `ibge-municipalities`, "
        "`network --distributor <slug>` (uma por vez), `municipalities` e `report`. "
        "Evidências em `reports/sp_*.json`.",
        "",
    ]
    return "\n".join(lines)
