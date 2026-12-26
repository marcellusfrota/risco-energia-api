"""Raiz de composição da administração (`luzometro-admin`): banco e fotos da vitrine (D-039) e
envio ao bucket de dados (D-040).

Desenvolvimento (na pasta api/):
    uv run --package luzometro-api luzometro-admin --help
"""

import logging

import typer

from luzometro_api.application.bundle import BundleStore
from luzometro_api.application.publishing import ObjectStore
from luzometro_api.domain.errors import StorageUnavailableError
from luzometro_api.infrastructure.database.engine import create_database_engine, describe_database
from luzometro_api.infrastructure.database.export import export_sqlite
from luzometro_api.infrastructure.database.migrate import upgrade_database
from luzometro_api.infrastructure.database.product_repository import SqlProductRepository
from luzometro_api.infrastructure.media.file_photo_library import FilePhotoLibrary
from luzometro_api.infrastructure.publication.local_records import LocalForecastRecords
from luzometro_api.infrastructure.publication.local_source import LocalPublicationSource
from luzometro_api.infrastructure.settings import Settings
from luzometro_api.infrastructure.storage.s3_bundle_store import S3BundleStore
from luzometro_api.infrastructure.storage.s3_client import ADMIN_TIMEOUTS, create_s3_client
from luzometro_api.infrastructure.storage.s3_object_store import S3ObjectStore
from luzometro_api.presentation.cli.app import build_cli
from luzometro_api.presentation.cli.services import AdminServices, PublishingServices

logger = logging.getLogger(__name__)

NO_BUCKET = "Configure LUZOMETRO_DATA_BUCKET (no .env da pasta api/) com o nome do bucket de dados."


def open_store(bucket: str | None) -> ObjectStore:
    """O bucket de dados no S3. Só é chamado quando um envio precisa dele."""
    if bucket is None:
        raise StorageUnavailableError(NO_BUCKET)
    return S3ObjectStore(create_s3_client(ADMIN_TIMEOUTS), bucket)


def open_bundle(bucket: str | None) -> BundleStore:
    """O conjunto da rotina na nuvem, no mesmo bucket de dados (D-066)."""
    if bucket is None:
        raise StorageUnavailableError(NO_BUCKET)
    return S3BundleStore(create_s3_client(ADMIN_TIMEOUTS), bucket)


def build_admin(settings: Settings) -> typer.Typer:
    engine = create_database_engine(settings.database_url)
    logger.debug(
        "admin.start database=%s media_dir=%s",
        describe_database(settings.database_url),
        settings.media_dir.resolve(),
    )
    publishing = PublishingServices(
        open_store=lambda: open_store(settings.data_bucket),
        publication=LocalPublicationSource(settings.publication_dir),
        records=LocalForecastRecords(settings.publication_dir),
        export_database=lambda: export_sqlite(settings.database_url),
    )
    services = AdminServices(
        products=SqlProductRepository(engine),
        photos=FilePhotoLibrary(settings.media_dir),
        upgrade_database=lambda: upgrade_database(engine),
        publishing=publishing,
        open_bundle=lambda: open_bundle(settings.data_bucket),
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
