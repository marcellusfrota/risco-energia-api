"""Painel circuito-dia por distribuidora (desenho da Fase 2 §6), com o painel do Ceará."""

import shutil
from datetime import date
from typing import Annotated, Any

import typer

from risco_energia_ce.audit_cli.app import EXIT_SOURCE_ERROR, write_json
from risco_energia_ce.config import PANEL_WINDOW, PROJECT_ROOT
from risco_energia_ce.errors import RiscoEnergiaError
from risco_energia_ce.ingestion.download import FREE_SPACE_MARGIN_BYTES
from risco_energia_ce.model_cli.app import app, logger
from risco_energia_ce.modeling.panel import build_panel
from risco_energia_ce.modeling.region_inputs import write_model_inputs
from risco_energia_ce.profiling.columns import connect
from risco_energia_ce.region_paths import RegionPaths
from risco_energia_ce.regions import get_region


@app.command("panel")
def panel_cmd(state: Annotated[str, typer.Option("--state")]) -> None:
    """Trechos do modelo (D-046, circuito único) e painel circuito-dia de cada distribuidora."""
    region = get_region(state)
    paths = RegionPaths(region)
    start, end = (date.fromisoformat(d) for d in PANEL_WINDOW)
    con = connect()
    out: dict[str, Any] = {"periodo": list(PANEL_WINDOW), "por_distribuidora": {}}
    for d in region.distributors:
        dp = paths.distributor(d.slug)
        inputs = (dp.trechos, dp.join_audit, dp.circuits, dp.shapes, dp.consumers)
        absent = [p.name for p in inputs if not p.exists()]
        if absent:
            typer.echo(f"{d.slug}: faltam {absent}. Rode a auditoria (`risco audit`).", err=True)
            raise typer.Exit(EXIT_SOURCE_ERROR)
        free = shutil.disk_usage(PROJECT_ROOT).free
        if free < FREE_SPACE_MARGIN_BYTES:
            typer.echo(
                f"Espaço livre ({free} B) abaixo da folga de {FREE_SPACE_MARGIN_BYTES} B.",
                err=True,
            )
            raise typer.Exit(EXIT_SOURCE_ERROR)
        try:
            counts = write_model_inputs(
                con,
                dp.trechos,
                dp.join_audit,
                dp.shapes,
                dp.consumers,
                dp.model_trechos,
                dp.circuits_geo,
            )
            counts["painel"] = build_panel(
                con, [dp.model_trechos], dp.circuits, dp.circuits_geo, dp.panel, start, end
            )
        except RiscoEnergiaError as exc:
            logger.error("model.panel.failed slug=%s error=%s", d.slug, exc)
            typer.echo(f"{d.slug}: erro no painel: {exc}", err=True)
            raise typer.Exit(EXIT_SOURCE_ERROR) from exc
        finally:
            # Intermediário que dá para refazer: sai para não ocupar disco.
            dp.model_trechos.unlink(missing_ok=True)
        counts["bytes_painel"] = dp.panel.stat().st_size
        out["por_distribuidora"][d.slug] = counts
        typer.echo(
            f"{d.slug}: {counts['painel']['linhas']} linhas, "
            f"{counts['painel']['circuitos']} circuitos, {counts['bytes_painel']} B"
        )
    out["bytes_paineis"] = sum(x["bytes_painel"] for x in out["por_distribuidora"].values())
    out["espaco_livre_bytes"] = shutil.disk_usage(PROJECT_ROOT).free
    write_json(paths.report("painel"), out)
    typer.echo(f"Painéis: {out['bytes_paineis']} B; livre no C: {out['espaco_livre_bytes']} B")
