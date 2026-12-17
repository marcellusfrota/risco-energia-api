"""Raiz de composição na AWS Lambda (D-040): o mesmo app, lendo cópias do bucket em /tmp.

Handler `luzometro_api.lambda_main.handler` (Python 3.13, arm64). Configuração pelas variáveis
de sempre, com os caminhos em /tmp, mais o bucket:
    LUZOMETRO_PUBLICATION_DIR=/tmp/luzometro/publicacao
    LUZOMETRO_DATABASE_URL=sqlite:////tmp/luzometro/banco/luzometro.db
    LUZOMETRO_MEDIA_DIR=/tmp/luzometro/midia
    LUZOMETRO_CORS_ORIGINS=https://luzometro.com.br
    LUZOMETRO_DATA_BUCKET=<bucket de dados>
"""

import logging
import time
from collections.abc import Callable
from functools import cache
from typing import Any

from fastapi import FastAPI
from mangum import Mangum
from mangum.types import LambdaContext, LambdaEvent

from luzometro_api.application.ports import SnapshotReader
from luzometro_api.application.publishing import (
    DATABASE_KEY,
    ObjectStore,
    publication_key,
    publication_name,
)
from luzometro_api.domain.states import SUPPORTED_STATES
from luzometro_api.infrastructure.database.engine import create_readonly_engine, sqlite_file
from luzometro_api.infrastructure.database.product_repository import SqlProductRepository
from luzometro_api.infrastructure.media.file_photo_library import FilePhotoLibrary
from luzometro_api.infrastructure.publication.file_reader import FileSnapshotReader
from luzometro_api.infrastructure.settings import Settings
from luzometro_api.infrastructure.storage.mirrored_file import MirroredFile
from luzometro_api.infrastructure.storage.mirrored_ports import (
    MirroredPhotoStore,
    RefreshingProductReader,
    RefreshingSnapshotReader,
)
from luzometro_api.infrastructure.storage.s3_client import LAMBDA_TIMEOUTS, create_s3_client
from luzometro_api.infrastructure.storage.s3_object_store import S3ObjectStore
from luzometro_api.presentation.app import create_app

logger = logging.getLogger(__name__)


def _publication_reader(
    settings: Settings, store: ObjectStore, state: str, clock: Callable[[], float]
) -> SnapshotReader:
    """Leitor de um estado sobre a cópia local do arquivo dele, conferida no bucket (D-054)."""
    mirror = MirroredFile(
        store,
        publication_key(state),
        settings.publication_dir / publication_name(state),
        interval_s=settings.mirror_interval_s,
        clock=clock,
    )
    return RefreshingSnapshotReader(
        mirror.refresh, FileSnapshotReader(settings.publication_dir, state)
    )


def build_lambda_app(
    settings: Settings, store: ObjectStore, clock: Callable[[], float] = time.monotonic
) -> FastAPI:
    """O app com as portas de leitura sobre cópias locais, conferidas no bucket pelo espelho."""
    database_path = sqlite_file(settings.database_url)
    engine = create_readonly_engine(database_path)
    database = MirroredFile(
        store,
        DATABASE_KEY,
        database_path,
        interval_s=settings.mirror_interval_s,
        on_change=engine.dispose,
        clock=clock,
    )
    readers = {
        state: _publication_reader(settings, store, state, clock) for state in SUPPORTED_STATES
    }
    return create_app(
        readers,
        RefreshingProductReader(database.refresh, SqlProductRepository(engine)),
        MirroredPhotoStore(store, FilePhotoLibrary(settings.media_dir)),
        advertiser_form_url=settings.advertiser_form_url,
        cors_origins=settings.cors_origins,
        docs_enabled=settings.docs_enabled,
    )


@cache
def _adapter() -> Mangum:
    """Montado no primeiro pedido e reaproveitado enquanto a instância viver."""
    settings = Settings()
    logging.getLogger().setLevel(settings.log_level)
    if settings.data_bucket is None:
        raise RuntimeError("LUZOMETRO_DATA_BUCKET não configurado: a API na Lambda lê do bucket")
    store = S3ObjectStore(create_s3_client(LAMBDA_TIMEOUTS), settings.data_bucket)
    logger.info(
        "lambda.start bucket=%s mirror_interval_s=%d",
        settings.data_bucket,
        settings.mirror_interval_s,
    )
    return Mangum(build_lambda_app(settings, store), lifespan="off")


def handler(event: LambdaEvent, context: LambdaContext) -> dict[str, Any]:
    """Ponto de entrada da Lambda."""
    return _adapter()(event, context)
