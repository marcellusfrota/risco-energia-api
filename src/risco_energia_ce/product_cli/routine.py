"""Comandos da rotina na nuvem (D-066): `risco product files`, `due` e `check-release`."""

import json
import time
from collections.abc import Mapping
from datetime import date
from pathlib import Path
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
from risco_energia_ce.product.release_checks import release_problems, restore_publication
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

EXIT_RELEASE_BLOCKED = 5


def _state_or_exit() -> dict[int, YearState]:
    state = load_state(PRODUCT_STATE)
    if not state:
        typer.echo("Estado do produto ausente: rode `risco update`.", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR)
    return state


def _published_data(path: Path) -> Mapping[str, Any] | None:
    """Bloco `dados` de um arquivo publicado; `None` se ele não existe."""
    if not path.exists():
        return None
    data: Mapping[str, Any] = json.loads(path.read_text(encoding="utf-8"))["dados"]
    return data


def _published_forecast(uf: str) -> Mapping[str, Any]:
    data = _published_data(PUBLICATION_DIR / f"{uf}.json")
    return data["previsao"] if data else {}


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


def _blocked(uf: str, before: Path, today: date) -> tuple[str, ...]:
    new = _published_data(PUBLICATION_DIR / f"{uf}.json")
    if new is None:
        return ("o arquivo novo não foi gerado",)
    return release_problems(_published_data(before / f"{uf}.json"), new, today)


@app.command("check-release")
def check_release_cmd(
    anterior: Annotated[Path, typer.Option(help="Pasta com o `ce.json` e o `sp.json` no ar.")],
    hoje: Annotated[
        str | None, typer.Option(help="Data de referência AAAA-MM-DD (padrão: hoje).")
    ] = None,
    liberar: Annotated[
        bool, typer.Option(help="Mostra os problemas e publica assim mesmo.")
    ] = False,
) -> None:
    """Confere se a publicação nova pode ir ao ar no lugar da anterior.

    O estado com problema volta à versão anterior, e o outro segue. Saída 5: algum estado
    ficou para trás.
    """
    today = date.fromisoformat(hoje) if hoje else date.today()
    blocked = False
    for uf in PUBLISHED_STATES:
        problems = _blocked(uf, anterior, today)
        for problem in problems:
            typer.echo(f"{uf.upper()}: {problem}")
        if not problems or liberar:
            typer.echo(f"{uf.upper()}: {'liberado à mão' if problems else 'pode publicar'}")
            continue
        blocked = True
        restore_publication(anterior / f"{uf}.json", PUBLICATION_DIR / f"{uf}.json")
        typer.echo(f"{uf.upper()}: não publicado; continua a versão anterior")
    if blocked:
        raise typer.Exit(EXIT_RELEASE_BLOCKED)
