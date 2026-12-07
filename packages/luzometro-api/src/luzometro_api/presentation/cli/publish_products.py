"""`luzometro-admin products publish`: leva a vitrine ao bucket de dados (D-040)."""

import typer

from luzometro_api.application.use_cases.publishing.publish_products import PublishProducts
from luzometro_api.presentation.cli.services import AdminServices, describe_size, friendly_errors


def add_publish_command(cli: typer.Typer, services: AdminServices) -> None:
    @cli.command("publish")
    def publish() -> None:
        """Envia ao bucket de dados as fotos que faltam e uma cópia do banco."""
        publishing = services.publishing
        with friendly_errors():
            result = PublishProducts(
                services.products,
                services.photos,
                publishing.export_database,
                publishing.open_store(),
            ).execute()
        photos = ", ".join(result.photos_sent) or "nenhuma (já estavam lá)"
        typer.echo(
            f"Vitrine publicada. Produtos visíveis: {result.active}. Fotos enviadas: {photos}. "
            f"Banco: {describe_size(result.database_size)}."
        )
