"""Listar, mostrar ou ocultar e remover produtos."""

from luzometro_api.application.ports import Clock, PhotoLibrary, ProductRepository
from luzometro_api.application.use_cases.products.common import (
    discard_if_unused,
    get_or_fail,
    utc_now,
)
from luzometro_api.domain.products import Product, ProductChanges, showcase_order


class ListProducts:
    def __init__(self, products: ProductRepository) -> None:
        self._products = products

    def execute(self) -> tuple[Product, ...]:
        """Todos, ativos e ocultos, na ordem da vitrine."""
        return tuple(showcase_order(self._products.list_all()))


class SetProductActive:
    def __init__(self, products: ProductRepository, clock: Clock = utc_now) -> None:
        self._products = products
        self._clock = clock

    def execute(self, product_id: int, active: bool) -> Product:
        current = get_or_fail(self._products, product_id)
        if current.active == active:
            return current
        return self._products.save(ProductChanges(active=active).apply(current, self._clock()))


class RemoveProduct:
    def __init__(self, products: ProductRepository, photos: PhotoLibrary) -> None:
        self._products = products
        self._photos = photos

    def execute(self, product_id: int) -> Product:
        removed = get_or_fail(self._products, product_id)
        self._products.delete(product_id)
        discard_if_unused(self._photos, self._products, removed.photo)
        return removed
