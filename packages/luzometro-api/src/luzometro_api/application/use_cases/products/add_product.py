"""Cadastrar um produto."""

from dataclasses import dataclass

from luzometro_api.application.ports import Clock, PhotoLibrary, ProductRepository
from luzometro_api.application.use_cases.products.common import (
    SavedProduct,
    ensure_unique_url,
    next_position,
    store_photo,
    utc_now,
)
from luzometro_api.domain.categories import check_category
from luzometro_api.domain.products import (
    MAX_STORE_CHARS,
    MAX_TITLE_CHARS,
    NewProduct,
    check_position,
    clean_text,
    clean_url,
)


@dataclass(frozen=True)
class ProductInput:
    title: str
    store: str
    url: str
    photo: bytes
    category: str
    position: int | None = None  # None: entra no fim da vitrine
    active: bool = True


class AddProduct:
    def __init__(
        self, products: ProductRepository, photos: PhotoLibrary, clock: Clock = utc_now
    ) -> None:
        self._products = products
        self._photos = photos
        self._clock = clock

    def execute(self, data: ProductInput) -> SavedProduct:
        title = clean_text(data.title, "título", MAX_TITLE_CHARS)
        store = clean_text(data.store, "loja", MAX_STORE_CHARS)
        url = clean_url(data.url)
        category = check_category(data.category)
        ensure_unique_url(self._products, url)
        position = (
            check_position(data.position)
            if data.position is not None
            else next_position(self._products)
        )
        photo, warnings = store_photo(self._photos, data.photo)
        new = NewProduct(title, store, url, photo, category, position, data.active)
        return SavedProduct(self._products.add(new, self._clock()), warnings)
