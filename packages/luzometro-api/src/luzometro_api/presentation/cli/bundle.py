"""`luzometro-admin bundle pull` e `push`: o conjunto de arquivos da rotina na nuvem (D-066)."""

import json
from pathlib import Path
from typing import Annotated

import typer

from luzometro_api.application.bundle import TransferResult
from luzometro_api.application.use_cases.bundle.pull import PullBundle
from luzometro_api.application.use_cases.bundle.push import PushBundle
from luzometro_api.domain.errors import BundleIntegrityError
from luzometro_api.presentation.cli.services import (
    AdminServices,
    describe_size,
    friendly_errors,
    read_file,
)

Root = Annotated[Path, typer.Option("--raiz", help="Pasta api/ da máquina que roda a rotina.")]


def _parse_list(content: bytes) -> dict[str, list[str]]:
    """Os grupos do JSON de `risco product files`. Raises: BundleIntegrityError."""
    try:
        groups = json.loads(content)["grupos"]
        valid = bool(groups) and all(
            isinstance(paths, list) and all(isinstance(p, str) for p in paths)
            for paths in groups.values()
        )
    except (ValueError, KeyError, TypeError, AttributeError):
        valid = False
    if not valid:
        raise BundleIntegrityError("A lista não tem o formato de `risco product files`.")
    return {str(group): paths for group, paths in groups.items()}


def _describe(verb: str, result: TransferResult) -> str:
    return (
        f"{verb} {result.changed} arquivo(s), {describe_size(result.size)}; "
        f"{result.unchanged} já estavam iguais."
    )


def build_bundle_cli(services: AdminServices) -> typer.Typer:
    cli = typer.Typer(no_args_is_help=True, help="Arquivos da rotina na nuvem.")

    @cli.command("pull")
    def pull(
        raiz: Root,
        grupo: Annotated[
            list[str], typer.Option(help="estado, publicacao ou remontagem; pode repetir.")
        ],
    ) -> None:
        """Baixa os grupos pedidos para os mesmos caminhos dentro da raiz."""
        with friendly_errors():
            result = PullBundle(services.open_bundle(), raiz).execute(grupo)
        typer.echo(_describe("Baixados", result))

    @cli.command("push")
    def push(
        raiz: Root,
        lista: Annotated[Path, typer.Option(help="Saída de `risco product files`.")],
    ) -> None:
        """Envia os arquivos da lista que mudaram; o índice vai por último."""
        content = read_file(lista)
        with friendly_errors():
            files = _parse_list(content)
            result = PushBundle(services.open_bundle(), raiz).execute(files)
        typer.echo(_describe("Enviados", result))

    return cli
