"""Raiz de composição: lê a configuração, monta os adaptadores e cria o app.

Desenvolvimento (na pasta api/):
    uv run --package luzometro-api uvicorn luzometro_api.main:app --reload --port 8000
"""

import logging

from fastapi import FastAPI

from luzometro_api.domain.states import SUPPORTED_STATES
from luzometro_api.infrastructure.database.engine import create_database_engine, describe_database
from luzometro_api.infrastructure.database.product_repository import SqlProductRepository
from luzometro_api.infrastructure.media.file_photo_library import FilePhotoLibrary
from luzometro_api.infrastructure.publication.file_reader import FileSnapshotReader
from luzometro_api.infrastructure.settings import Settings
from luzometro_api.presentation.app import create_app

logger = logging.getLogger(__name__)


def build_app(settings: Settings) -> FastAPI:
    logging.basicConfig(
        level=settings.log_level,
        format="%(asctime)s level=%(levelname)s logger=%(name)s %(message)s",
    )
    engine = create_database_engine(settings.database_url)
    logger.info(
        "api.start publication_dir=%s database=%s media_dir=%s docs=%s",
        settings.publication_dir.resolve(),
        describe_database(settings.database_url),
        settings.media_dir.resolve(),
        settings.docs_enabled,
    )
    readers = {
        state: FileSnapshotReader(settings.publication_dir, state) for state in SUPPORTED_STATES
    }
    return create_app(
        readers,
        SqlProductRepository(engine),
        FilePhotoLibrary(settings.media_dir),
        advertiser_form_url=settings.advertiser_form_url,
        cors_origins=settings.cors_origins,
        docs_enabled=settings.docs_enabled,
    )


app = build_app(Settings())
