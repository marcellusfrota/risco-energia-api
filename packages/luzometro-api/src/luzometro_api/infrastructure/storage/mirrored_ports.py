"""As portas da API sobre as cópias do bucket (D-040): antes de ler, confere se o bucket mudou.

As fotos não precisam de conferência: o nome é o hash do conteúdo, então uma foto guardada
nunca fica velha. Elas são baixadas na primeira vez que alguém as pede.
"""

import logging
from collections.abc import Callable

from luzometro_api.application.ports import PhotoLibrary, ProductReader, SnapshotReader
from luzometro_api.application.publishing import MEDIA_PREFIX, ObjectStore
from luzometro_api.application.snapshot import Snapshot
from luzometro_api.domain.errors import StorageUnavailableError, StoredObjectNotFoundError
from luzometro_api.domain.products import Product
from luzometro_api.domain.showcase import is_valid_photo_name

logger = logging.getLogger(__name__)


class RefreshingSnapshotReader:
    def __init__(self, refresh: Callable[[], None], inner: SnapshotReader) -> None:
        self._refresh = refresh
        self._inner = inner

    def read(self) -> Snapshot:
        self._refresh()
        return self._inner.read()


class RefreshingProductReader:
    def __init__(self, refresh: Callable[[], None], inner: ProductReader) -> None:
        self._refresh = refresh
        self._inner = inner

    def list_active(self) -> list[Product]:
        self._refresh()
        return self._inner.list_active()


class MirroredPhotoStore:
    def __init__(self, store: ObjectStore, local: PhotoLibrary) -> None:
        self._store = store
        self._local = local

    def read_photo(self, name: str) -> bytes | None:
        cached = self._local.read_photo(name)
        if cached is not None or not is_valid_photo_name(name):
            return cached
        try:
            fetched = self._store.fetch(MEDIA_PREFIX + name)
        except (StoredObjectNotFoundError, StorageUnavailableError) as exc:
            logger.warning("mirror.photo_unavailable name=%s error=%s", name, exc.message)
            return None
        if fetched is None:  # só com ETag no pedido, que aqui não vai
            return None
        try:
            self._local.save_photo(name, fetched.content)
        except OSError as exc:  # sem espaço em /tmp: serve assim mesmo
            logger.error("mirror.photo_write_failed name=%s error=%s", name, exc)
        return fetched.content
