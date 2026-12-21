"""Conferência dos números da página da distribuidora antes de qualquer tela (D-056).

Lê as publicações de teste do esquema 3 e junta o que o usuário precisa conferir: as páginas
como publicadas, os valores de expurgo contra o dicionário oficial, as duas regras de
"mantidos" do CE, os retratos usados no atraso de publicação e o tamanho das páginas.
"""

import json
from collections.abc import Mapping, Sequence
from datetime import date, datetime
from pathlib import Path
from typing import Any

import duckdb

from risco_energia_ce.config import (
    CIRCUITS_GEO_PATH,
    JOIN_AUDIT_PATH,
    PRODUCT_STATE,
    PRODUCT_TRECHOS,
    TRECHOS_HISTORY_PATH,
)
from risco_energia_ce.errors import MissingInputError
from risco_energia_ce.modeling.region_inputs import audited_counts
from risco_energia_ce.product.distributor_inputs import expurgo_group_sql
from risco_energia_ce.product.distributor_quality import network_counts
from risco_energia_ce.product.publication_regression import publication_differences
from risco_energia_ce.product.state_build import ce_snapshot, manifest_snapshots, raw_by_year
from risco_energia_ce.product.update import YearState, load_state, snapshot_of
from risco_energia_ce.profiling.columns import parquet_relation
from risco_energia_ce.region_paths import RegionPaths
from risco_energia_ce.regions import CE, SP

# Leiaute novo (texto em `DscMotivoExpurgo`) a partir do arquivo de 2026.
NEW_LAYOUT_YEAR = 2026

# Textos copiados do dicionário oficial do leiaute antigo (PDF do recurso, página 3).
EXPURGO_DICTIONARY: dict[str, Any] = {
    "recurso": "101e4650-6a02-4f1f-8034-4c267b1ea462",
    "nome": "Dicionário de dados (dados até dez/2025)",
    "versao": "1.0 (11-10-2022)",
    "campo_no_dicionario": "IdeMotivoExpurgo",
    "campo_no_arquivo": "IdeMotivoInterrupcao",
    "codigos": {
        "0": "Não houve expurgo",
        "1": (
            "Falha nas instalações da unidade consumidora que não provoque interrupção em "
            "instalações de terceiros"
        ),
        "2": (
            "Interrupção decorrente de obras de interesse exclusivo do consumidor e que afete "
            "somente a unidade consumidora do mesmo"
        ),
        "3": "Interrupção em situação de emergência",
        "4": (
            "Suspensão por inadimplemento do consumidor ou por deficiência técnica e/ou de "
            "segurança das instalações da unidade consumidora que não provoque interrupção em "
            "instalações de terceiros, previstas em regulamentação"
        ),
        "5": "Vinculadas a programas de racionamento instituídos pela União",
        "6": "Ocorridas em dia crítico",
        "7": "Oriundas de atuação de esquemas de alívio de carga solicitado pelo ONS",
        "8": "Interrupção de origem externa ao sistema de distribuição",
    },
}

STATES = ("ce", "sp")


def expurgo_values(con: duckdb.DuckDBPyConnection, trechos: Sequence[Path]) -> list[dict[str, Any]]:
    """Valores do motivo de expurgo nos trechos lidos, com o grupo que a página lhes dá.

    O leiaute sai do ano do arquivo (`ano`): antigo antes de 2026 (código de 0 a 8), novo
    depois (texto). Os arquivos se somam.
    """
    counts: dict[tuple[str, str | None, str], int] = {}
    for path in trechos:
        rows = con.execute(
            f"""
            SELECT CASE WHEN ano < {NEW_LAYOUT_YEAR} THEN 'antigo' ELSE 'novo' END,
                   CAST(expurgo AS VARCHAR), {expurgo_group_sql("expurgo")}, count(*)
            FROM {parquet_relation(path)} GROUP BY 1, 2, 3
            """
        ).fetchall()
        for layout, value, group, n in rows:
            key = (str(layout), None if value is None else str(value), str(group))
            counts[key] = counts.get(key, 0) + int(n)
    ordered = sorted(counts.items(), key=lambda kv: (kv[0][0], kv[0][1] is not None, kv[0][1]))
    return [
        {"leiaute": layout, "valor": value, "grupo": group, "trechos": n}
        for (layout, value, group), n in ordered
    ]


def rule_comparison(
    con: duckdb.DuckDBPyConnection, trechos: Path, join_audit: Path, circuits_geo: Path
) -> dict[str, dict[str, Any]]:
    """Por ano, as contagens pela junção auditada e pela regra da ficha do CE (alimentador
    entre os circuitos com rede)."""
    audited = audited_counts(con, trechos, join_audit)
    network = network_counts(con, [trechos], circuits_geo)
    return {
        year: {"juncao_auditada": audited[year], "circuitos_com_rede": network[year]}
        for year in sorted(audited)
        if year in network
    }


def page_sizes(publication: Mapping[str, Any]) -> dict[str, int]:
    """Bytes em UTF-8 do JSON compacto da `pagina` de cada distribuidora."""
    return {
        d["codigo"]: len(
            json.dumps(d["pagina"], ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        )
        for d in publication["dados"]["distribuidoras"]
    }


def _iso(day: date | None) -> str | None:
    return day.isoformat() if day else None


def snapshot_records(state: Mapping[int, YearState]) -> dict[str, Any]:
    """Retratos do arquivo mais recente da rotina: o do estado, o do manifesto e o do disco."""
    raw = raw_by_year(state)
    if not raw:
        return {"ce": None, "sp": None, "achado": None}
    year = max(raw)
    record = state[year]
    path = raw[year]
    disk = path.stat().st_size if path.exists() else None
    manifest = manifest_snapshots(year)
    estado = {"tamanho_bytes": record.size_bytes, "retrato": record.last_modified}
    chosen = (
        snapshot_of(path, [(record.size_bytes, record.last_modified), *manifest])
        if path.exists()
        else None
    )
    finding = None
    if disk is not None and disk != record.size_bytes:
        same = [m for s, m in manifest if s == disk]
        origin = f", do retrato {same[0]} no manifesto das fontes" if same else ""
        finding = (
            f"O `estado.json` da rotina registra, no arquivo de {year}, {record.size_bytes} B "
            f"e retrato {record.last_modified}; o disco tem {disk} B{origin}. O CE usa o retrato "
            "do estado (o arquivo de que o produto do CE saiu); SP usa o do arquivo que a "
            "remontagem leu."
        )
    return {
        "ce": {
            "ano": year,
            "estado": estado,
            "disco_bytes": disk,
            "batem": disk == record.size_bytes,
            "retrato_usado": _iso(ce_snapshot(product=True)),
        },
        "sp": {
            "ano": year,
            "estado": estado,
            "manifesto": [{"tamanho_bytes": s, "retrato": m} for s, m in manifest],
            "disco_bytes": disk,
            "escolhido": _iso(chosen),
        },
        "achado": finding,
    }


def _trechos_of(slug: str) -> list[Path]:
    if slug == CE.distributors[0].slug:
        paths = [TRECHOS_HISTORY_PATH, PRODUCT_TRECHOS]
    else:
        paths = [RegionPaths(SP).distributor(slug).trechos]
    absent = [str(p) for p in paths if not p.exists()]
    if absent:
        raise MissingInputError(f"Trechos de {slug} ausentes: {absent}.")
    return paths


def _read(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise MissingInputError(f"Publicação ausente: {path}.")
    doc: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return doc


def build_distributors_report(
    con: duckdb.DuckDBPyConnection,
    publications: Path,
    reference: Path | None,
    generated_at: datetime,
) -> dict[str, Any]:
    """Relatório de conferência a partir de `<publications>/{ce,sp}.json` (esquema 3).

    `reference` guarda as publicações anteriores, para o tamanho e a regressão.
    """
    report: dict[str, Any] = {
        "gerado_em": generated_at.isoformat(timespec="seconds"),
        "publicacoes": {},
        "paginas": {},
        "tamanhos": {},
        "regressao": {},
        "expurgo": {"dicionario": EXPURGO_DICTIONARY, "valores": {}},
    }
    for uf in STATES:
        path = publications / f"{uf}.json"
        doc = _read(path)
        dists = doc["dados"]["distribuidoras"]
        if any("pagina" not in d for d in dists):
            raise MissingInputError(f"{path}: sem `pagina` (esquema {doc['versao_esquema']}).")
        report["publicacoes"][uf] = {
            "caminho": str(path),
            "gerado_em": doc["gerado_em"],
            "versao_esquema": doc["versao_esquema"],
            "bytes": path.stat().st_size,
        }
        report["paginas"][uf] = [
            {"codigo": d["codigo"], "nome": d["nome"], "pagina": d["pagina"]} for d in dists
        ]
        sizes = page_sizes(doc)
        ref_path = reference / f"{uf}.json" if reference else None
        ref = _read(ref_path) if ref_path and ref_path.exists() else None
        report["tamanhos"][uf] = {
            "paginas": sizes,
            "soma_paginas": sum(sizes.values()),
            "arquivo": path.stat().st_size,
            "referencia": (
                {"versao_esquema": ref["versao_esquema"], "bytes": ref_path.stat().st_size}
                if ref and ref_path
                else None
            ),
        }
        report["regressao"][uf] = publication_differences(ref, doc) if ref else None
        for d in dists:
            report["expurgo"]["valores"][d["codigo"]] = expurgo_values(
                con, _trechos_of(d["codigo"])
            )
    report["ce_regras_mantidos"] = rule_comparison(
        con, PRODUCT_TRECHOS, JOIN_AUDIT_PATH, CIRCUITS_GEO_PATH
    )
    report["retratos"] = snapshot_records(load_state(PRODUCT_STATE))
    return report
