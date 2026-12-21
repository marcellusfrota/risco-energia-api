"""Markdown da conferência da página da distribuidora (`reports/f3_distribuidoras.md`)."""

from collections import Counter
from collections.abc import Mapping, Sequence
from typing import Any

from risco_energia_ce.reporting.fmt import dec, frac, n, share

CONFIRMED = "`CONFIRMADO_EM_DADOS`"
DOCUMENTED = "`DOCUMENTADO`"
GROUPS = ("sem_expurgo", "dia_critico", "emergencia", "origem_externa", "outros")
GROUP_LABELS = ("sem expurgo", "dia crítico", "emergência", "origem externa", "outros")
COUNT_KEYS = ("lidos", "quase_duplicados", "sem_circuito_unico", "mantidos")
CITY_ROWS = 10
PAGE_BUDGET_BYTES = 200_000
RULES = (("junção auditada", "juncao_auditada"), ("com rede", "circuitos_com_rede"))


def _month(m: str) -> str:
    return m[:7]


def _months(ms: Sequence[str]) -> str:
    return ", ".join(_month(m) for m in ms) or "—"


def _shares(expurgo: Mapping[str, float] | None) -> list[str]:
    return [share(expurgo.get(g), 1) if expurgo else "—" for g in GROUPS]


def _header(p: Mapping[str, Any]) -> list[str]:
    c = p["cabecalho"]
    return [
        f"### Cabeçalho ({CONFIRMED})",
        "",
        "| circuitos | consumidores | cidades com ficha | sem ficha | divididas |",
        "|---:|---:|---:|---:|---:|",
        f"| {n(c['circuitos'])} | {n(c['consumidores'])} | {n(c['cidades_com_ficha'])} "
        f"| {n(c['cidades_sem_ficha'])} | {n(c['cidades_divididas'])} |",
        "",
    ]


def _series(s: Mapping[str, Any]) -> list[str]:
    out = [
        f"### Série anual ({CONFIRMED})",
        "",
        "Por consumidor, só não programadas. Expurgo: parcela das horas-consumidor.",
        "",
        "| ano | horas | interrupções | 10 piores dias | "
        + " | ".join(GROUP_LABELS)
        + " | meses sem dado |",
        "|---:|---:|---:|---:|" + "---:|" * len(GROUPS) + "---|",
    ]
    for a in s["anos"]:
        out.append(
            f"| {a['ano']} | {dec(a['horas'], 1)} | {dec(a['interrupcoes'], 2)} "
            f"| {share(a['piores_dias_parcela'], 1)} | "
            + " | ".join(_shares(a["expurgo"]))
            + f" | {_months(a['meses_sem_dado'])} |"
        )
    out.append("")
    r = s["recente"]
    if r is None:
        return [*out, "Sem comparação do ano corrente.", ""]
    fora = ", ".join(str(m) for m in r["meses_fora"]) or "nenhum"
    out += [
        f"### {r['ano']} contra os mesmos meses de {r['anterior']['ano']} ({CONFIRMED})",
        "",
        f"Meses: {r['rotulo']}; meses fora dos dois lados: {fora}.",
        "",
        "| período | horas | interrupções | " + " | ".join(GROUP_LABELS) + " |",
        "|---|---:|---:|" + "---:|" * len(GROUPS),
    ]
    for label, v in ((str(r["ano"]), r["atual"]), (str(r["anterior"]["ano"]), r["anterior"])):
        out.append(
            f"| {label} | {dec(v['horas'], 1)} | {dec(v['interrupcoes'], 2)} | "
            + " | ".join(_shares(v["expurgo"]))
            + " |"
        )
    return [*out, ""]


def _character(c: Mapping[str, Any]) -> list[str]:
    out = [f"### Caráter, {c['periodo']} ({CONFIRMED})", ""]
    d = c["duracao"]
    out.append(
        f"- Duração (afetados das não programadas): mediana {n(d['mediana_min'])} min; "
        f"acima de 4 h {share(d['parcela_acima_4h'], 1)}; acima de 24 h "
        f"{share(d['parcela_acima_24h'], 2)}."
        if d
        else "- Duração: sem dados."
    )
    w = c["piores_dias"]
    if w:
        days = ", ".join(f"{x['data']} ({share(x['parcela'], 1)})" for x in w["dias"])
        out.append(f"- 10 piores dias: {share(w['parcela'], 1)} das horas-consumidor: {days}.")
    else:
        out.append("- 10 piores dias: sem dados.")
    out.append(f"- Programadas: {share(c['programadas'], 1)} das horas-consumidor.")
    hours = " · ".join(f"{h}h {share(x, 1)}" for h, x in enumerate(c["hora_inicio"]))
    return [*out, f"- Hora de início (afetados): {hours}.", ""]


def _cities(c: Mapping[str, Any]) -> list[str]:
    rows = c["linhas"]
    bands = Counter("oculto" if r.get("oculto") else r["faixa"] for r in rows)
    split = sum(1 for r in rows if r["dividida"])
    reasons = Counter(r["motivo"] for r in c["sem_ficha"])
    out = [
        f"### Cidades ({CONFIRMED})",
        "",
        f"Média da distribuidora: {dec(c['media_horas'], 1)} h. {n(len(rows))} cidades: "
        + ", ".join(f"{k} {n(v)}" for k, v in sorted(bands.items()))
        + f"; divididas {n(split)}. Sem ficha: "
        + (", ".join(f"{k} {n(v)}" for k, v in sorted(reasons.items())) or "nenhuma")
        + ".",
        "",
        f"Primeiras {CITY_ROWS} pelo código:",
        "",
        "| código | horas | razão | faixa | dividida |",
        "|---|---:|---:|---|---|",
    ]
    for r in sorted(rows, key=lambda r: r["codigo"])[:CITY_ROWS]:
        if r.get("oculto"):
            out.append(f"| {r['codigo']} | — | — | oculto | {'sim' if r['dividida'] else 'não'} |")
        else:
            out.append(
                f"| {r['codigo']} | {dec(r['horas'], 1)} | {dec(r['razao'], 2)} | {r['faixa']} "
                f"| {'sim' if r['dividida'] else 'não'} |"
            )
    return [*out, ""]


def _quality(d: Mapping[str, Any]) -> list[str]:
    hit = d["acerto_municipio"]
    out = [
        f"### Qualidade dos dados ({CONFIRMED})",
        "",
        f"- Dados até {d['dados_ate']}; retrato {d['retrato'] or '—'}; último mês publicado "
        f"{d['ultimo_mes_publicado'] or '—'}; atraso {n(d['atraso_dias'])} dias.",
        f"- Meses sem dado: {_months(d['meses_sem_dado'])}.",
        (
            f"- Acerto do município em {hit['ano']}: {frac(hit['acertos'], hit['total'])}."
            if hit
            else "- Acerto do município: sem medida."
        ),
        "",
        "| ano | lidos | quase-duplicados | sem circuito único | mantidos | causas sem grupo "
        "| códigos repetidos |",
        "|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in d["por_ano"]:
        out.append(
            f"| {r['ano']} | "
            + " | ".join(n(r[k]) for k in (*COUNT_KEYS, "causas_sem_grupo", "codigos_repetidos"))
            + " |"
        )
    return [*out, ""]


def _model(m: Mapping[str, Any]) -> list[str]:
    out = [f"### Modelo no holdout ({CONFIRMED})", ""]
    if not m:
        return [*out, "Sem holdout.", ""]
    for horizon, block in m.items():
        out += [
            f"{horizon}: {block['modelo']}",
            "",
            "| critério | valor | limite | situação |",
            "|---|---:|---:|---|",
        ]
        for c in block["criterios"]:
            status = "dentro" if c["dentro"] else "**fora**"
            out.append(
                f"| {c['criterio']} | {dec(c['valor'], 3)} | {dec(c['limite'], 3)} | {status} |"
            )
        out.append("")
    return out


def _distributor(uf: str, d: Mapping[str, Any]) -> list[str]:
    p = d["pagina"]
    return [
        f"## {d['nome']} ({uf.upper()})",
        "",
        *_header(p),
        *_series(p["serie"]),
        *_character(p["carater"]),
        *_cities(p["cidades"]),
        *_quality(p["dados"]),
        *_model(p["modelo"]),
    ]


def _expurgo(e: Mapping[str, Any]) -> list[str]:
    dic = e["dicionario"]
    observed = {
        v["valor"]: v["grupo"]
        for rows in e["valores"].values()
        for v in rows
        if v["leiaute"] == "antigo"
    }
    out = [
        "## Motivo de expurgo",
        "",
        f'Dicionário oficial ({DOCUMENTED}): "{dic["nome"]}", versão {dic["versao"]}, recurso '
        f"`{dic['recurso']}`. O campo se chama `{dic['campo_no_dicionario']}` no dicionário e "
        f"`{dic['campo_no_arquivo']}` no arquivo.",
        "",
        "| código | texto do dicionário | grupo na página |",
        "|---|---|---|",
    ]
    for code, text in dic["codigos"].items():
        out.append(f"| {code} | {text} | {observed.get(code, 'não aparece nos dados')} |")
    out += ["", f"Valores encontrados nos trechos lidos ({CONFIRMED}):", ""]
    for slug, rows in e["valores"].items():
        out += [f"**{slug}**", "", "| leiaute | valor | grupo | trechos |", "|---|---|---|---:|"]
        for v in rows:
            value = "(vazio)" if v["valor"] is None else v["valor"]
            out.append(f"| {v['leiaute']} | {value} | {v['grupo']} | {n(v['trechos'])} |")
        out.append("")
    return out


def _rules(rules: Mapping[str, Any]) -> list[str]:
    out = [
        f"## Mantidos no CE: junção auditada contra circuitos com rede ({CONFIRMED})",
        "",
        "A página do CE usa a regra da ficha (alimentador entre os circuitos com rede); a "
        "junção auditada só cobre 2025 e 2026.",
        "",
        "| ano | regra | lidos | quase-duplicados | sem circuito único | mantidos |",
        "|---:|---|---:|---:|---:|---:|",
    ]
    for year, r in rules.items():
        for label, key in RULES:
            counts = " | ".join(n(r[key][k]) for k in COUNT_KEYS)
            out.append(f"| {year} | {label} | {counts} |")
    return [*out, ""]


def _snapshots(s: Mapping[str, Any]) -> list[str]:
    out = [f"## Retratos do atraso de publicação ({CONFIRMED})", ""]
    ce, sp = s["ce"], s["sp"]
    if ce is None or sp is None:
        return [*out, "Estado da rotina sem arquivos.", ""]
    est = ce["estado"]
    out.append(
        f"- CE, arquivo de {ce['ano']}: estado {n(est['tamanho_bytes'])} B, retrato "
        f"{est['retrato']}; disco {n(ce['disco_bytes'])} B; "
        f"{'batem' if ce['batem'] else 'não batem'}. Retrato usado: {ce['retrato_usado']}."
    )
    manifest = "; ".join(f"{n(m['tamanho_bytes'])} B, {m['retrato']}" for m in sp["manifesto"])
    out.append(
        f"- SP, arquivo de {sp['ano']}: estado {n(est['tamanho_bytes'])} B; manifesto "
        f"{manifest or '—'}; disco {n(sp['disco_bytes'])} B. Retrato escolhido: {sp['escolhido']}."
    )
    if s["achado"]:
        out.append(f"- **Achado:** {s['achado']}")
    return [*out, ""]


def _sizes(t: Mapping[str, Any], regression: Mapping[str, Any]) -> list[str]:
    out = [
        f"## Tamanhos e regressão ({CONFIRMED})",
        "",
        "| estado | soma das páginas | arquivo novo | referência | diferença do arquivo |",
        "|---|---:|---:|---:|---:|",
    ]
    for uf, v in t.items():
        ref = v["referencia"]
        ref_txt = f"{n(ref['bytes'])} B (esquema {ref['versao_esquema']})" if ref else "—"
        diff = f"{n(v['arquivo'] - ref['bytes'])} B" if ref else "—"
        out.append(
            f"| {uf.upper()} | {n(v['soma_paginas'])} B | {n(v['arquivo'])} B "
            f"| {ref_txt} | {diff} |"
        )
    out.append("")
    for uf, v in t.items():
        pages = ", ".join(f"{k} {n(b)} B" for k, b in v["paginas"].items())
        out.append(f"- {uf.upper()}, por página: {pages}.")
        if v["soma_paginas"] > PAGE_BUDGET_BYTES:
            out.append(f"  - **Achado:** passa de {n(PAGE_BUDGET_BYTES)} B por estado.")
    out.append("")
    for uf, diffs in regression.items():
        if diffs is None:
            out.append(f"- Regressão {uf.upper()}: sem referência.")
        elif not diffs:
            out.append(
                f"- Regressão {uf.upper()}: sem diferenças fora da versão, da data e das páginas."
            )
        else:
            listed = ", ".join(diffs[:20])
            out.append(f"- Regressão {uf.upper()}: **{len(diffs)} diferenças**: {listed}.")
    return [*out, ""]


def render_distributors_report(report: Mapping[str, Any]) -> str:
    """Markdown com uma seção por distribuidora e as conferências gerais no fim."""
    pubs = "; ".join(
        f"`{uf}.json` esquema {p['versao_esquema']}, gerado em {p['gerado_em']}, {n(p['bytes'])} B"
        for uf, p in report["publicacoes"].items()
    )
    lines = [
        "# Fase 3: conferência dos números da página da distribuidora",
        "",
        f"Gerado em {report['gerado_em']}. Publicações de teste: {pubs}. Nada publicado muda.",
        "",
        f"Classificação: números contados nos arquivos são {CONFIRMED}; o dicionário de "
        f"expurgo é {DOCUMENTED}.",
        "",
    ]
    for uf, dists in report["paginas"].items():
        for d in dists:
            lines += _distributor(uf, d)
    lines += _expurgo(report["expurgo"])
    lines += _rules(report["ce_regras_mantidos"])
    lines += _snapshots(report["retratos"])
    lines += _sizes(report["tamanhos"], report.get("regressao", {}))
    return "\n".join(lines).rstrip() + "\n"
