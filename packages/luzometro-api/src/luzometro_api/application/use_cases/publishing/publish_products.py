"""Publicar a vitrine no bucket de dados (D-040): as fotos que faltam e uma cópia do banco.

As fotos vão antes do banco: o banco publicado nunca aponta para uma foto que a API não acha.
Só vão as fotos dos produtos visíveis; a de um produto oculto vai quando ele voltar.
"""

from dataclasses import dataclass

from luzometro_api.application.ports import PhotoStore, ProductReader
from luzometro_api.application.publishing import (
    DATABASE_KEY,
    DATABASE_TYPE,
    MEDIA_PREFIX,
    DatabaseExport,
    ObjectStore,
)
from luzometro_api.domain.errors import PhotoNotFoundError
from luzometro_api.domain.showcase import photo_media_type


@dataclass(frozen=True)
class PublishedProducts:
    active: int
    photos_sent: tuple[str, ...]
    database_size: int


class PublishProducts:
    def __init__(
        self,
        products: ProductReader,
        photos: PhotoStore,
        export_database: DatabaseExport,
        store: ObjectStore,
    ) -> None:
        self._products = products
        self._photos = photos
        self._export = export_database
        self._store = store

    def execute(self) -> PublishedProducts:
        """Raises: ProductStoreUnavailableError ou PhotoNotFoundError (o banco não é enviado);
        StorageUnavailableError."""
        database = self._export()  # primeiro: se o banco não abre, nada é enviado
        active = self._products.list_active()
        sent = {key.removeprefix(MEDIA_PREFIX) for key in self._store.list_keys(MEDIA_PREFIX)}
        missing = tuple(sorted({p.photo for p in active} - sent))
        for name in missing:
            content = self._photos.read_photo(name)
            if content is None:
                raise PhotoNotFoundError(
                    f"A foto {name} está no cadastro, mas não na pasta de fotos "
                    "(LUZOMETRO_MEDIA_DIR)."
                )
            self._store.put(MEDIA_PREFIX + name, content, photo_media_type(name))
        self._store.put(DATABASE_KEY, database, DATABASE_TYPE)
        return PublishedProducts(len(active), missing, len(database))
