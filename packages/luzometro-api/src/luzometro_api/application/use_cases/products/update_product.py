"""Editar um produto: só os campos informados mudam."""

from dataclasses import dataclass, replace

from luzometro_api.application.ports import Clock, PhotoLibrary, ProductRepository
from luzometro_api.application.use_cases.products.common import (
    SavedProduct,
    discard_if_unused,
    ensure_unique_url,
    get_or_fail,
    store_photo,
    utc_now,
)
from luzometro_api.domain.categories import check_category
from luzometro_api.domain.products import (
    MAX_STORE_CHARS,
    MAX_TITLE_CHARS,
    ProductChanges,
    check_position,
    clean_text,
    clean_url,
)


@dataclass(frozen=True)
class ProductEdit:
    title: str | None = None
    store: str | None = None
    url: str | None = None
    photo: bytes | None = None
    position: int | None = None
    active: bool | None = None
    category: str | None = None


def _text(value: str | None, field: str, limit: int) -> str | None:
    return None if value is None else clean_text(value, field, limit)


class UpdateProduct:
    def __init__(
        self, products: ProductRepository, photos: PhotoLibrary, clock: Clock = utc_now
    ) -> None:
        self._products = products
        self._photos = photos
        self._clock = clock

    def execute(self, product_id: int, edit: ProductEdit) -> SavedProduct:
        current = get_or_fail(self._products, product_id)
        url = None if edit.url is None else clean_url(edit.url)
        if url is not None:
            ensure_unique_url(self._products, url, own_id=product_id)
        changes = ProductChanges(
            title=_text(edit.title, "título", MAX_TITLE_CHARS),
            store=_text(edit.store, "loja", MAX_STORE_CHARS),
            url=url,
            category=None if edit.category is None else check_category(edit.category),
            position=None if edit.position is None else check_position(edit.position),
            active=edit.active,
        )
        # A foto é guardada só depois de os textos passarem, para não sobrar arquivo órfão.
        photo, warnings = (
            (None, ()) if edit.photo is None else store_photo(self._photos, edit.photo)
        )
        if photo is not None:
            changes = replace(changes, photo=photo)
        updated = self._products.save(changes.apply(current, self._clock()))
        if photo is not None and photo != current.photo:
            discard_if_unused(self._photos, self._products, current.photo)
        return SavedProduct(updated, warnings)
