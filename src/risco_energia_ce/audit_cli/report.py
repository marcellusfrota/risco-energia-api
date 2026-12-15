"""Relatório e recomendação do gate SP-0 (desenho §5, saída)."""

import json
from dataclasses import asdict
from pathlib import Path
from typing import Annotated, Any

import pandas as pd
import typer

from risco_energia_ce.audit_cli.app import EXIT_SOURCE_ERROR, app, write_json
from risco_energia_ce.config import DATA_DIR, RAW_DIR, SITE_MIN_UC
from risco_energia_ce.geo.municipality_coverage import municipality_coverage
from risco_energia_ce.ingestion.download import directory_size
from risco_energia_ce.region_paths import RegionPaths
from risco_energia_ce.regions import get_region
from risco_energia_ce.reporting.region_audit_report import render_region_audit
from risco_energia_ce.sources.http import utc_now_iso
from risco_energia_ce.sources.ibge_localities import load_municipalities
from risco_energia_ce.validation.region_gate import distributor_gate, state_gate

# Os maiores municípios sem ficha própria que vão para o relatório (o JSON da medida tem todos).
FAILING_SHOWN = 15


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


@app.command("report")
def report_cmd(state: Annotated[str, typer.Option("--state")]) -> None:
    """Junta as evidências, aplica os critérios e grava o relatório do gate SP-0."""
    region = get_region(state)
    paths = RegionPaths(region)
    municipalities_report = paths.report("municipios")
    prevalence_report = paths.report("prevalencia")
    localizable_report = paths.report("localizaveis_municipio")
    required_files = (
        municipalities_report,
        prevalence_report,
        localizable_report,
        paths.circuits_municipality,
    )
    for required in required_files:
        if not required.exists():
            typer.echo(f"{required} ausente: rode as etapas anteriores.", err=True)
            raise typer.Exit(EXIT_SOURCE_ERROR)
    mun = _load(municipalities_report)["por_distribuidora"]
    prevalence = _load(prevalence_report)
    localizable = _load(localizable_report)
    gates, interruptions = [], {}
    for d in region.distributors:
        dp = paths.distributor(d.slug)
        interruptions[d.slug] = _load(dp.report("interrupcoes"))
        if not dp.report("juncao").exists() or "municipio" not in mun.get(d.slug, {}):
            continue
        gates.append(
            distributor_gate(
                d.slug,
                _load(dp.report("juncao")),
                mun[d.slug]["municipio"],
                prevalence["por_distribuidora"][d.slug],
                localizable["por_distribuidora"].get(d.slug, {"municipios": 0, "passam": 0}),
            )
        )
    recommendation, reasons = state_gate(gates, bool(localizable["capital"]["passa"]))
    circuits = pd.read_parquet(paths.circuits_municipality)
    served = pd.read_parquet(paths.served_municipalities)
    municipalities = load_municipalities(paths.municipalities, region.ibge_prefix)
    coverage = municipality_coverage(municipalities, circuits, served, SITE_MIN_UC)
    payload: dict[str, Any] = {
        "estado": region.name,
        "gerado_em": utc_now_iso(),
        "recomendacao": {"estado": recommendation, "motivos": list(reasons)},
        "distribuidoras": [asdict(g) for g in gates],
        "interrupcoes": {
            slug: {
                "trechos_total": item["trechos_total"],
                **{k: item["publicacao"][k] for k in ("ultimo_mes_com_volume", "atraso_dias")},
                "causas_sem_grupo": item["causas"]["sem_grupo"],
            }
            for slug, item in interruptions.items()
        },
        "prevalencia": prevalence,
        "cobertura": {
            key: coverage[key]
            for key in ("municipios", "por_classe", "divididos_entre_distribuidoras")
        },
        "localizaveis_municipio": {
            **{key: localizable[key] for key in ("ano", "limiar", "ficha_propria", "capital")},
            "abaixo_do_limiar": localizable["abaixo_do_limiar"][:FAILING_SHOWN],
            "abaixo_do_limiar_total": len(localizable["abaixo_do_limiar"]),
        },
        "disco": {
            "data_raw_bytes": directory_size(RAW_DIR),
            "data_interim_estado_bytes": directory_size(paths.interim_dir),
            "data_processed_estado_bytes": directory_size(paths.processed_dir),
            "data_referencia_ce_bytes": directory_size(DATA_DIR / "referencia_ce"),
        },
    }
    write_json(paths.report("f0_viabilidade"), payload)
    paths.report("f0_viabilidade", "md").write_text(
        render_region_audit(payload), encoding="utf-8", newline="\n"
    )
    typer.echo(f"Recomendação: {recommendation}. Relatório: {paths.report('f0_viabilidade', 'md')}")
