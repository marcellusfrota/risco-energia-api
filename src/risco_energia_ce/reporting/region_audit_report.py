"""Relatório do gate SP-0 em markdown (desenho §5, saída)."""

from typing import Any

from risco_energia_ce.reporting.fmt import n, pct, share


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


def _municipality_lines(payload: dict[str, Any]) -> list[str]:
    cov = payload["cobertura"]
    loc = payload["localizaveis_municipio"]
    own, capital = loc["ficha_propria"], loc["capital"]
    classes = ", ".join(f"{k}: {n(v)}" for k, v in cov["por_classe"].items())
    lines = [
        f"- Pela rede: {n(cov['municipios'])} municípios; {classes}; "
        f"{n(cov['divididos_entre_distribuidoras'])} divididos entre distribuidoras.",
        f"- Com o critério por município ({loc['ano']}): {n(own['passam'])} de "
        f"{n(own['municipios'])} municípios com ficha própria passam, com "
        f"{n(own['uc_que_passam'])} de {n(own['uc_total'])} consumidores "
        f"({pct(own['uc_que_passam'], own['uc_total'])}).",
        f"- Capital ({capital['municipio_ibge']}): {n(capital['trechos'])} trechos, "
        f"{share(capital['parcela_localizavel'], 2)} localizáveis.",
        "",
        f"Maiores municípios sem ficha própria ({n(len(loc['abaixo_do_limiar']))} de "
        f"{n(loc['abaixo_do_limiar_total'])}):",
        "",
        "| Município | Código IBGE | Consumidores | Trechos | Localizáveis |",
        "|---|---|---|---|---|",
    ]
    for r in loc["abaixo_do_limiar"]:
        lines.append(
            f"| {r['nome']} | {r['municipio_ibge']} | {n(r['uc_total'])} | {n(r['trechos'])} | "
            f"{share(r['parcela_localizavel'], 2)} |"
        )
    return [*lines, ""]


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
        "Limiares do Ceará (`reports/f0_5_granularidade.md` §1), medidos no município "
        "publicado (SPECS §6.5, D-049):",
        "- município (2026, somando as distribuidoras): 99% ou mais dos trechos com um único "
        "circuito e 99% ou mais com geometria; abaixo disso, o município fica sem ficha "
        "própria, e os circuitos seguem o município dominante;",
        "- distribuidora: NO-GO se nenhum município dela passar; CONDITIONAL com menos de 99% "
        "dos trechos de 2026 com código IBGE válido ou menos de 95% de acerto do município "
        "dominante;",
        "- estado: sem ficha própria para a capital, NO-GO;",
        "- proposta: o rótulo informa pouco se mais da metade dos circuitos é positiva em "
        "90% ou mais das semanas (CONDITIONAL).",
        "",
        "Os localizáveis da distribuidora inteira (2025–2026) ficam na tabela só como informação.",
        "",
        "## 3. Por distribuidora",
        "",
        "| Distribuidora | Municípios que passam | Localizáveis (2025–2026) | Com geometria | "
        "Código IBGE válido | Acerto do município | Quase sempre positivos (semana) | "
        "Recomendação | Motivos |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for g in payload["distribuidoras"]:
        lines.append(
            f"| {g['slug']} | {n(g['municipalities_passing'])} de {n(g['municipalities'])} | "
            f"{share(g['localizable'], 1)} | {share(g['with_geometry'], 1)} | "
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
    lines += ["## 6. Municípios", "", *_municipality_lines(payload)]
    lines += [
        "",
        "## 7. Disco",
        "",
        *(f"- {k}: {n(v)} bytes" for k, v in payload["disco"].items()),
        "",
        "## 8. Reprodução",
        "",
        "`risco audit interruptions --state sp`, `prevalence`, `ibge-municipalities`, "
        "`network --distributor <slug>` (uma por vez), `municipalities`, "
        "`municipal-localizable` e `report`. "
        "Evidências em `reports/sp_*.json`.",
        "",
    ]
    return "\n".join(lines)
