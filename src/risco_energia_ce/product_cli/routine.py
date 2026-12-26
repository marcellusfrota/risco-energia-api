"""Comandos da rotina na nuvem (D-066): `risco product files`."""

import json

import typer

from risco_energia_ce.audit_cli.app import EXIT_SOURCE_ERROR
from risco_energia_ce.config import PRODUCT_STATE, PROJECT_ROOT
from risco_energia_ce.errors import RiscoEnergiaError
from risco_energia_ce.product.bundle import bundle_files, product_bundle
from risco_energia_ce.product.update import load_state
from risco_energia_ce.product_cli.app import app


@app.command("files")
def files_cmd() -> None:
    """Lista, em JSON, os arquivos que a rotina precisa em outra máquina, por grupo."""
    state = load_state(PRODUCT_STATE)
    if not state:
        typer.echo("Estado do produto ausente: rode `risco update`.", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR)
    try:
        groups = bundle_files(PROJECT_ROOT, product_bundle(state))
    except RiscoEnergiaError as exc:
        typer.echo(f"Erro: {exc}", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR) from exc
    typer.echo(json.dumps({"grupos": groups}, ensure_ascii=False, indent=2))
