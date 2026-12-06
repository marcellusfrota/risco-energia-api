"""Raiz de composição da administração (`luzometro-admin`): banco e fotos da vitrine (D-039).

Desenvolvimento (na pasta api/):
    uv run --package luzometro-api luzometro-admin --help
"""

import logging

import typer

from luzometro_api.infrastructure.database.engine import create_database_engine, describe_database
from luzometro_api.infrastructure.database.migrate import upgrade_database
from luzometro_api.infrastructure.database.product_repository import SqlProductRepository
from luzometro_api.infrastructure.media.file_photo_library import FilePhotoLibrary
from luzometro_api.infrastructure.settings import Settings
from luzometro_api.presentation.cli.app import build_cli
from luzometro_api.presentation.cli.services import AdminServices

logger = logging.getLogger(__name__)


def build_admin(settings: Settings) -> typer.Typer:
    engine = create_database_engine(settings.database_url)
    logger.debug(
        "admin.start database=%s media_dir=%s",
        describe_database(settings.database_url),
        settings.media_dir.resolve(),
    )
    services = AdminServices(
        products=SqlProductRepository(engine),
        photos=FilePhotoLibrary(settings.media_dir),
        upgrade_database=lambda: upgrade_database(engine),
    )
    return build_cli(services)


def main() -> None:
    settings = Settings()
    # A saída do comando já diz o que aconteceu; o log fica para avisos e erros.
    logging.basicConfig(
        level=logging.DEBUG if settings.log_level == "DEBUG" else logging.WARNING,
        format="%(asctime)s level=%(levelname)s logger=%(name)s %(message)s",
    )
    build_admin(settings)()
