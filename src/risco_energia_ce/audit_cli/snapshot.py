"""Conferência do arquivo anual de interrupções registrado em config/downloads.yaml."""

from typing import Annotated

import typer

from risco_energia_ce.audit_cli.app import EXIT_SOURCE_ERROR, app
from risco_energia_ce.config import DOWNLOADS_RECORD, PROJECT_ROOT
from risco_energia_ce.errors import RiscoEnergiaError
from risco_energia_ce.ingestion.download import find_record, load_records
from risco_energia_ce.profiling.columns import connect
from risco_energia_ce.validation.raw_snapshot import check_annual_file


@app.command("snapshot-check")
def snapshot_check_cmd(year: Annotated[int, typer.Option("--year")] = 2026) -> None:
    """Confere linhas e colunas do arquivo anual baixado."""
    try:
        records = load_records(DOWNLOADS_RECORD)
        record = find_record(records, "aneel_interrupcoes", f"{year}.parquet")
        checked = check_annual_file(connect(), PROJECT_ROOT / record.path, year)
    except RiscoEnergiaError as exc:
        typer.echo(f"Erro: {exc}", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR) from exc
    typer.echo(f"{record.path}: {checked.rows} linhas; colunas ausentes: {checked.missing_columns}")
    if not checked.usable:
        raise typer.Exit(EXIT_SOURCE_ERROR)
