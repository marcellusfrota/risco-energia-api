"""Monta a linha de comando com as portas recebidas da raiz de composição."""

import typer

from luzometro_api.presentation.cli.bundle import build_bundle_cli
from luzometro_api.presentation.cli.products import build_products_cli
from luzometro_api.presentation.cli.publication import build_publication_cli
from luzometro_api.presentation.cli.services import AdminServices, friendly_errors


def build_cli(services: AdminServices) -> typer.Typer:
    app = typer.Typer(
        no_args_is_help=True,
        help="Administração do Luzômetro: esquema do banco, produtos da vitrine e envio à AWS.",
    )
    db = typer.Typer(no_args_is_help=True, help="Esquema do banco.")

    @db.command("upgrade")
    def upgrade() -> None:
        """Cria ou atualiza as tabelas (migrações)."""
        with friendly_errors():
            revision = services.upgrade_database()
        typer.echo(f"Banco atualizado (revisão {revision}).")

    app.add_typer(db, name="db")
    app.add_typer(build_products_cli(services), name="products")
    app.add_typer(build_publication_cli(services), name="publication")
    app.add_typer(build_bundle_cli(services), name="bundle")
    return app
