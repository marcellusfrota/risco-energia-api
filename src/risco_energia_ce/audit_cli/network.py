"""Etapas 3 e 4 da auditoria (desenho §5): rede da BDGD e junção, uma distribuidora por vez."""

import shutil
from dataclasses import asdict
from typing import Annotated, Any

import typer

from risco_energia_ce.audit_cli.app import EXIT_SOURCE_ERROR, app, write_json
from risco_energia_ce.config import (
    AUDIT_PEAK_BUDGET_BYTES,
    BDGD_REFERENCE_YEAR,
    BDGD_SELECTED_DATES,
    PROJECT_ROOT,
    RAW_DIR,
)
from risco_energia_ce.errors import DataSchemaError, RiscoEnergiaError
from risco_energia_ce.geo.network_extract import NetworkOutputs, extract_network, remove_archive
from risco_energia_ce.ingestion.download import (
    check_budget,
    directory_size,
    plan_downloads,
    run_downloads,
)
from risco_energia_ce.matching.feeder_join import (
    SP_RULES,
    build_join_audit,
    join_metrics,
)
from risco_energia_ce.profiling.columns import connect
from risco_energia_ce.region_paths import DistributorPaths, RegionPaths
from risco_energia_ce.regions import get_region
from risco_energia_ce.sources.discover import bdgd_source
from risco_energia_ce.sources.http import make_client
from risco_energia_ce.sources.models import Selection
from risco_energia_ce.sources.regional_manifest import upsert_source

# Em SP, depois das regras do Ceará: o NOME do CTMT (Energisa, EDP), o código sem espaços
# (Enel SP, EDP) e o código só com letras e números (CPFL e Elektro em 2026); ver
# `matching/feeder_join.SP_RULES`.


def network_outputs(paths: DistributorPaths) -> NetworkOutputs:
    return NetworkOutputs(paths.circuits, paths.consumers, paths.shapes, paths.hulls)


@app.command("network")
def network_cmd(
    distributor: Annotated[str, typer.Option("--distributor")],
    state: Annotated[str, typer.Option("--state")] = "sp",
    discover_only: Annotated[bool, typer.Option("--discover-only")] = False,
) -> None:
    """Descobre, baixa, extrai e confere a BDGD; apaga o .zip; mede a junção."""
    region = get_region(state)
    d = region.distributor(distributor)
    region_paths = RegionPaths(region)
    paths = region_paths.distributor(d.slug)
    out = network_outputs(paths)
    source_id = f"aneel_bdgd_{d.slug}"
    try:
        if not paths.trechos.exists():
            raise DataSchemaError(f"{paths.trechos} ausente: rode `risco audit interruptions`.")
        if not all(p.exists() for p in out.all()):
            with make_client() as client:
                entry = bdgd_source(
                    client,
                    BDGD_SELECTED_DATES,
                    (),
                    hub_query=d.bdgd_hub_query,
                    distributor_tag=d.bdgd_tag,
                    source_id=source_id,
                )
                manifest = upsert_source(
                    region_paths.sources_manifest, entry, AUDIT_PEAK_BUDGET_BYTES
                )
                planned = plan_downloads(manifest, RAW_DIR, {Selection.SELECTED}, {source_id})
                for note in entry.notes:
                    typer.echo(f"Nota: {note}")
                if len(planned) != 1:
                    raise DataSchemaError(
                        f"{d.slug}: esperado 1 arquivo da BDGD {BDGD_SELECTED_DATES[0]}, "
                        f"achados {len(planned)}."
                    )
                plan = planned[0]
                typer.echo(
                    f"{plan.resource.name}: {plan.resource.size_bytes} B, {plan.resource.url}"
                )
                if discover_only:
                    return
                free = shutil.disk_usage(PROJECT_ROOT).free
                check_budget(planned, RAW_DIR, AUDIT_PEAK_BUDGET_BYTES, free)
                (record,) = run_downloads(
                    client, planned, PROJECT_ROOT, region_paths.downloads_record
                )
            archive = PROJECT_ROOT / record.path
            counts = extract_network(archive, out, region.metric_crs)
            removed = remove_archive(archive, record.sha256, out)
            write_json(
                paths.report("rede"),
                {
                    "bdgd": asdict(record),
                    "contagens": asdict(counts),
                    "zip_removido_bytes": removed,
                    "data_raw_bytes_depois": directory_size(RAW_DIR),
                },
            )
        per_rule = build_join_audit(
            connect(),
            paths.trechos,
            paths.circuits,
            paths.join_audit,
            BDGD_REFERENCE_YEAR,
            SP_RULES,
        )
        metrics = join_metrics(paths.join_audit)
    except RiscoEnergiaError as exc:
        typer.echo(f"Erro na rede de {d.slug}: {exc}", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR) from exc
    payload: dict[str, Any] = {
        "distribuidora": d.slug,
        "regras": [
            {"id": r.rule_id, "descricao": r.description, **per_rule[r.rule_id]} for r in SP_RULES
        ],
        **metrics,
    }
    write_json(paths.report("juncao"), payload)
    total = metrics["total"]["registros"]
    typer.echo(
        f"{d.slug}: {total['match_inequivoco']} de {total['elegiveis']} trechos com circuito "
        f"único; sem geometria {total['geometria_ausente']}."
    )
