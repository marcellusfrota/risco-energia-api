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
from risco_energia_ce.product.bundle import (
    GROUPS,
    PUBLISHED_STATES,
    bundle_files,
    product_bundle,
)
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
PUBLISH, SAME, BLOCKED = "publicar", "igual", "barrado"  # o que fazer com cada estado
UNREADABLE = (KeyError, TypeError, ValueError)  # JSON quebrado ou sem os campos esperados


def _state_or_exit() -> dict[int, YearState]:
    state = load_state(PRODUCT_STATE)
    if not state:
        typer.echo("Estado do produto ausente: rode `risco update`.", err=True)
        raise typer.Exit(EXIT_SOURCE_ERROR)
    return state


def _without(fields: Mapping[str, Any], *names: str) -> dict[str, Any]:
    return {key: value for key, value in fields.items() if key not in names}


def _published(path: Path) -> Mapping[str, Any] | None:
    """Um arquivo publicado, sem as marcas de quando foi gerado; `None` se ele não existe.

    Sem elas, a mesma previsão calculada em outro dia é igual à que está no ar.

    Raises: um dos `UNREADABLE`.
    """
    if not path.exists():
        return None
    body = json.loads(path.read_text(encoding="utf-8"))
    data = dict(body["dados"])
    data["previsao"] = _without(dict(data["previsao"]), "hoje", "hoje_rotulo")
    return {**_without(body, "gerado_em"), "dados": _without(data, "gerado_em_rotulo")}


def _published_forecast(uf: str) -> Mapping[str, Any]:
    """Previsão no ar; vazia, que conta como desatualizada, se o arquivo falta ou não abre."""
    try:
        body = _published(PUBLICATION_DIR / f"{uf}.json")
    except UNREADABLE as exc:
        typer.echo(f"{uf.upper()}: não deu para ler o arquivo publicado ({exc!r})", err=True)
        return {}
    return body["dados"]["previsao"] if body else {}


def catalog_plan(state: Mapping[int, YearState]) -> UpdatePlan | None:
    """Compara o catálogo da ANEEL com o estado; `None` se ela não responder em 15 minutos."""

    def fetch() -> UpdatePlan:
        with make_client() as client:
            package = ckan.package_show(client, CKAN_INTERRUPTIONS_DATASET)
        return plan_update(dict(state), catalog_versions(package.resources), PRODUCT_YEARS)

    return plan_with_retries(fetch, time.sleep)


@app.command("files")
def files_cmd(
    grupo: Annotated[
        list[str] | None,
        typer.Option(help="estado, publicacao ou remontagem; pode repetir (padrão: os três)."),
    ] = None,
) -> None:
    """Lista, em JSON, os arquivos que a rotina precisa em outra máquina, por grupo."""
    wanted = grupo or list(GROUPS)
    if unknown := sorted(set(wanted) - set(GROUPS)):
        raise typer.BadParameter(f"grupo desconhecido: {', '.join(unknown)}")
    state = _state_or_exit()
    try:
        groups = bundle_files(PROJECT_ROOT, product_bundle(state), wanted)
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


def _outcome(uf: str, before: Path, today: date, by_hand: bool) -> tuple[str, tuple[str, ...]]:
    """O que fazer com o estado e os problemas achados. À mão, os problemas não barram, mas um
    arquivo novo que falta ou não abre barra sempre."""
    try:
        new = _published(PUBLICATION_DIR / f"{uf}.json")
    except UNREADABLE as exc:
        return BLOCKED, (f"não deu para ler o arquivo novo ({exc!r})",)
    if new is None:
        return BLOCKED, ("o arquivo novo não foi gerado",)
    previous = None
    try:
        previous = _published(before / f"{uf}.json")
        problems = release_problems(previous["dados"] if previous else None, new["dados"], today)
    except UNREADABLE as exc:
        problems = (f"não deu para ler o arquivo que está no ar ({exc!r})",)
    if problems and not by_hand:
        return BLOCKED, problems
    return SAME if new == previous else PUBLISH, problems


def _verdict(outcome: str, by_hand: bool) -> str:
    if outcome == BLOCKED:
        return "não publicado; continua a versão anterior"
    if outcome == SAME:
        return "igual ao que está no ar; não precisa enviar"
    return "liberado à mão" if by_hand else "pode publicar"


@app.command("check-release")
def check_release_cmd(
    anterior: Annotated[Path, typer.Option(help="Pasta com o `ce.json` e o `sp.json` no ar.")],
    hoje: Annotated[
        str | None, typer.Option(help="Data de referência AAAA-MM-DD (padrão: hoje).")
    ] = None,
    liberar: Annotated[
        bool, typer.Option(help="Mostra os problemas e publica assim mesmo.")
    ] = False,
    resultado: Annotated[
        Path | None,
        typer.Option(help="Grava aqui, em JSON, o de cada estado: publicar, igual ou barrado."),
    ] = None,
) -> None:
    """Confere se a publicação nova pode ir ao ar no lugar da anterior.

    O estado com problema volta à versão anterior, e o outro segue. Saída 5: algum estado
    ficou para trás.
    """
    today = date.fromisoformat(hoje) if hoje else date.today()
    outcomes: dict[str, str] = {}
    for uf in PUBLISHED_STATES:
        outcomes[uf], problems = _outcome(uf, anterior, today, liberar)
        if outcomes[uf] == BLOCKED:
            restore_publication(anterior / f"{uf}.json", PUBLICATION_DIR / f"{uf}.json")
        for line in (*problems, _verdict(outcomes[uf], by_hand=bool(problems))):
            typer.echo(f"{uf.upper()}: {line}")
    if resultado:
        resultado.write_text(json.dumps(outcomes), encoding="utf-8")
    if BLOCKED in outcomes.values():
        raise typer.Exit(EXIT_RELEASE_BLOCKED)
