"""`luzometro-admin publication push`: envia ao bucket de dados o arquivo de cada estado (D-040,
D-054)."""

from datetime import UTC
from typing import Annotated

import typer

from luzometro_api.application.use_cases.publishing.keep_history import HistoryResult, KeepHistory
from luzometro_api.application.use_cases.publishing.push_publication import (
    PushPublication,
    PushResult,
)
from luzometro_api.domain.states import SUPPORTED_STATES
from luzometro_api.presentation.cli.services import AdminServices, describe_size, friendly_errors


def _describe(result: PushResult) -> str:
    label = result.state.upper()
    if result.pushed is None:
        return f"{label}: não enviada. {result.error}"
    when = result.pushed.generated_at.astimezone(UTC)
    return (
        f"{label}: publicação enviada: versão {result.pushed.version[:12]}, gerada em "
        f"{when:%Y-%m-%d %H:%M} UTC, {describe_size(result.pushed.size)}."
    )


def _describe_history(result: HistoryResult) -> str:
    label = result.state.upper()
    if result.error is not None:
        return f"{label}: histórico incompleto. {result.error}"
    return f"{label}: histórico guardado em {result.folder}."


def build_publication_cli(services: AdminServices) -> typer.Typer:
    cli = typer.Typer(no_args_is_help=True, help="Arquivos de publicação da rotina diária.")
    publishing = services.publishing

    @cli.command("push")
    def push(
        historico: Annotated[
            bool, typer.Option("--historico", help="Guarda também a cópia e as chances.")
        ] = False,
    ) -> None:
        """Valida o arquivo de cada estado e envia ao bucket de dados (LUZOMETRO_DATA_BUCKET) os
        que passarem. A falha de um estado não impede os outros; com alguma falha, sai com 1.

        Com `--historico`, os estados enviados ganham também uma pasta em `historico/`. Uma
        falha aí não desfaz a publicação, mas o comando sai com 1."""
        with friendly_errors():
            store = publishing.open_store()
        results = PushPublication(publishing.publication, store).execute_all(SUPPORTED_STATES)
        for result in results:
            typer.echo(_describe(result), err=result.pushed is None)
        failed = any(r.pushed is None for r in results)
        if historico:
            sent = [r.state for r in results if r.pushed is not None]
            keep = KeepHistory(publishing.publication, publishing.records, store)
            for kept in keep.execute_all(sent):
                typer.echo(_describe_history(kept), err=kept.error is not None)
                failed = failed or kept.error is not None
        if failed:
            raise typer.Exit(1)

    return cli
