"""Comandos da rotina na nuvem (D-066): `risco product files` e `risco product due`."""

import json
import time
from collections.abc import Mapping
from datetime import date
from typing import Annotated, Any

import typer

from risco_energia_ce.audit_cli.app import EXIT_SOURCE_ERROR
from risco_energia_ce.config import (
    CKAN_INTERRUPTIONS_DATASET,
    PRODUCT_STATE,
    PRODUCT_YEARS,
    PROJECT_ROOT,
    PUBLICATION_DIR,
)
from risco_energia_ce.errors import RiscoEnergiaError
from risco_energia_ce.product.bundle import PUBLISHED_STATES, bundle_files, product_bundle
from risco_energia_ce.product.due import due, plan_with_retries
from risco_energia_ce.product.update import (
    UpdatePlan,
    YearState,
    catalog_versions,
    load_state,
    plan_update,
)
from risco_energia_ce.product_cli.app import app
from risco_energia_ce.sources import ckan
from risco_energia_ce.sources.http import make_client


def _state_or_exit() -> dict[int, YearState]:
    state = load_state(PRODUCT_STATE)
    if not state:
        typer.echo("Estado do produto ausente: rode `risco update`.", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR)
    return state


def _published_forecast(uf: str) -> Mapping[str, Any]:
    path = PUBLICATION_DIR / f"{uf}.json"
    if not path.exists():
        return {}
    forecast: Mapping[str, Any] = json.loads(path.read_text(encoding="utf-8"))["dados"]["previsao"]
    return forecast


def catalog_plan(state: Mapping[int, YearState]) -> UpdatePlan | None:
    """Compara o catálogo da ANEEL com o estado; `None` se ela não responder em 15 minutos."""

    def fetch() -> UpdatePlan:
        with make_client() as client:
            package = ckan.package_show(client, CKAN_INTERRUPTIONS_DATASET)
        return plan_update(dict(state), catalog_versions(package.resources), PRODUCT_YEARS)

    return plan_with_retries(fetch, time.sleep)


@app.command("files")
def files_cmd() -> None:
    """Lista, em JSON, os arquivos que a rotina precisa em outra máquina, por grupo."""
    state = _state_or_exit()
    try:
        groups = bundle_files(PROJECT_ROOT, product_bundle(state))
    except RiscoEnergiaError as exc:
        typer.echo(f"Erro: {exc}", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR) from exc
    typer.echo(json.dumps({"grupos": groups}, ensure_ascii=False, indent=2))


@app.command("due")
def due_cmd(
    hoje: Annotated[
        str | None, typer.Option(help="Data de referência AAAA-MM-DD (padrão: hoje).")
    ] = None,
) -> None:
    """Diz, em JSON, se há algo a fazer hoje: `nada`, `publicar` ou `remontar`.

    `catalogo_ok` falso: a ANEEL não respondeu, e a decisão só olha a semana e o mês.
    """
    state = _state_or_exit()
    today = date.fromisoformat(hoje) if hoje else date.today()
    published = {uf: _published_forecast(uf) for uf in PUBLISHED_STATES}
    result = due(published, today, catalog_plan(state))
    body = {"acao": result.action, "motivos": result.reasons, "catalogo_ok": result.catalog_ok}
    typer.echo(json.dumps(body, ensure_ascii=False, indent=2))
