"""Relatório da perspectiva da quadra chuvosa (D-031): método, validação e cenários."""

from typing import Any

from risco_energia_ce.reporting.fmt import dec, n, share, signed, signed_share

DRIVER_LABEL = {"chuva": "chuva (anomalia relativa)", "temperatura": "temperatura máxima (°C)"}


def render_outlook_report(r: dict[str, Any]) -> str:
    d = r["definicoes"]
    a0, a1 = d["anos_referencia"]
    v = r["validacao"]
    s = v["somas"]
    est = r["estado"]
    low, high = d["quantis"]
    lines = [
        f"# Perspectiva da quadra chuvosa de {d['ano_alvo']}",
        "",
        "Gerado por `risco season-outlook` (D-031). **Cenários, não previsão**: horas sem energia "
        "por consumidor de fevereiro a maio, se o El Niño seguir até a quadra. Método fixado "
        "antes dos resultados, no desenho `2026-12-03-perspectiva-quadra-design.md`.",
        "",
        "## Definições",
        "",
        f"- Quadras de referência: {a0} a {a1}. Linha de base: média das horas por consumidor "
        "na quadra, por município e mecanismo.",
        f"- {n(d['municipios'])} municípios com pelo menos 50 consumidores; "
        f"{n(round(d['uc_total']))} consumidores (BDGD 2025) no denominador.",
        "- Sensibilidade pela origem, `r = β·x`, nos meses de quadra do estado. `r` e `x` usam a "
        "média do mesmo mês nas quadras de referência, a mesma referência da linha de base.",
        f"- Incerteza: {n(d['reamostragens'])} reamostragens de quadras inteiras (semente "
        f"{d['semente']}), de {share(low)} a {share(high)}. A faixa cobre só a incerteza de β, "
        "não a variação de um ano para o outro.",
        "",
        "## 1. Cobertura do mapeamento circuito → município",
        "",
        "| Ano | UC-horas da quadra | Parte usada |",
        "|---|---|---|",
    ]
    for c in r["cobertura"]:
        lines.append(f"| {c['ano']} | {n(round(c['uc_horas']))} | {share(c['frac_usada'], 1)} |")
    lines += [
        "",
        "## 2. Sensibilidade ao clima (estado)",
        "",
        "| Mecanismo | Variável | β | Faixa de β | Meses | Faixa de x no ajuste |",
        "|---|---|---|---|---|---|",
    ]
    for row in r["sensibilidades"]:
        lines.append(
            f"| {row['mecanismo']} | {DRIVER_LABEL[row['variavel']]} | {signed(row['beta'])} | "
            f"{signed(row['p10'])} a {signed(row['p90'])} | {row['meses']} | "
            f"{signed(row['x_min'])} a {signed(row['x_max'])} |"
        )
    lo_rain, hi_rain = r["faixa_chuva_quadras_referencia"]
    lines += [
        "",
        f"## 3. Cenários de {d['ano_alvo']}",
        "",
        f"Chuva contra a média das quadras de {a0} a {a1} "
        f"({n(round(r['chuva_quadra_referencia_mm']))} mm); temperatura máxima contra a média do "
        f"mesmo mês, nos {r['meses_el_nino_temperatura']} meses de El Niño de {a0} a {a1}. Nas "
        f"quadras de referência, a chuva variou de {signed_share(lo_rain)} a "
        f"{signed_share(hi_rain)}.",
        "",
        "| Cenário | Chuva | Temperatura | Raios | Vento e árvores | Equipamento e sobrecarga | "
        "Fora da faixa do ajuste |",
        "|---|---|---|---|---|---|---|",
    ]
    for c in r["cenarios"]:
        m = c["mecanismos"]
        lines.append(
            f"| {c['nome']} | {signed_share(c['chuva'])} | {signed(c['temperatura'], 1)} °C | "
            f"{signed_share(m['raios']['variacao'])} | "
            f"{signed_share(m['vento e árvores']['variacao'])} | "
            f"{signed_share(m['equipamento e sobrecarga']['variacao'])} | "
            f"{', '.join(c['extrapolacao']) or 'não'} |"
        )
    lines += [
        "",
        "Quadras de El Niño da série longa da FUNCEME:",
        "",
        "| Ano | RONI da quadra | Chuva |",
        "|---|---|---|",
    ]
    for q in r["quadras_el_nino"]:
        lines.append(f"| {q['ano']} | {dec(q['roni_quadra'])} | {signed_share(q['chuva'])} |")
    verdict = (
        "**entra na tela**"
        if v["usar_clima"]
        else "**não entra na tela** (a tela mostra só a linha de base e a faixa histórica)"
    )
    lines += [
        "",
        "## 4. Validação: deixar uma quadra de fora",
        "",
        "Horas por consumidor na quadra. (a) Só a linha de base das outras quadras. (b) Com o "
        "clima observado no ano deixado de fora: mede o teto do método.",
        "",
        "| Ano | Chuva | Temperatura | Observado no estado | (a) | (b) | Erro no estado (a) | "
        "Erro no estado (b) | Erro municipal (a) | Erro municipal (b) |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for y in v["por_ano"]:
        lines.append(
            f"| {y['ano']} | {signed_share(y['chuva'])} | {signed(y['temperatura'], 1)} °C | "
            f"{dec(y['observado_estado'], 1)} | {dec(y['base_estado'], 1)} | "
            f"{dec(y['clima_estado'], 1)} | {dec(y['erro_estado_base'])} | "
            f"{dec(y['erro_estado_clima'])} | {dec(y['erro_municipios_base'])} | "
            f"{dec(y['erro_municipios_clima'])} |"
        )
    lines += [
        f"| Soma | | | | | | {dec(s['erro_estado_base'])} | {dec(s['erro_estado_clima'])} | "
        f"{dec(s['erro_municipios_base'])} | {dec(s['erro_municipios_clima'])} |",
        "",
        "Regra fixada antes dos resultados: o ajuste pelo clima entra só se (b) errar menos que "
        f"(a) no estado e nos municípios. Resultado: o ajuste pelo clima {verdict}.",
        "",
        "## 5. Estado",
        "",
        f"- Quadras de {a0} a {a1}: média de {dec(est['historico']['media'], 1)} h por "
        f"consumidor (de {dec(est['historico']['minimo'], 1)} a "
        f"{dec(est['historico']['maximo'], 1)} h).",
    ]
    for c in r["cenarios"]:
        e = est["cenarios"][c["id"]]
        lines.append(
            f"- {c['nome']}: {dec(e['central'], 1)} h (de {dec(e['p10'], 1)} a "
            f"{dec(e['p90'], 1)} h)."
        )
    fonte = r.get("fonte_roni")
    if fonte:
        lines += ["", f"Fonte do RONI: `{fonte['arquivo']}` (sha256 `{fonte['sha256'][:16]}…`)."]
    lines.append("")
    return "\n".join(lines)
