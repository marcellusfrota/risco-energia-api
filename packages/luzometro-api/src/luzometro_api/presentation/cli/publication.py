"""`luzometro-admin publication push`: envia o arquivo de publicação ao bucket de dados (D-040)."""

from datetime import UTC

import typer

from luzometro_api.application.use_cases.publishing.push_publication import PushPublication
from luzometro_api.domain.states import LEGACY_STATE
from luzometro_api.presentation.cli.services import AdminServices, describe_size, friendly_errors


def build_publication_cli(services: AdminServices) -> typer.Typer:
    cli = typer.Typer(no_args_is_help=True, help="Arquivo de publicação da rotina diária.")
    publishing = services.publishing

    @cli.command("push")
    def push() -> None:
        """Valida o arquivo local do Ceará e o envia ao bucket de dados (LUZOMETRO_DATA_BUCKET)."""
        with friendly_errors():
            store = publishing.open_store()
            pushed = PushPublication(publishing.publication, store).execute(LEGACY_STATE)
        when = pushed.generated_at.astimezone(UTC)
        typer.echo(
            f"Publicação enviada: versão {pushed.version[:12]}, gerada em "
            f"{when:%Y-%m-%d %H:%M} UTC, {describe_size(pushed.size)}."
        )

    return cli
