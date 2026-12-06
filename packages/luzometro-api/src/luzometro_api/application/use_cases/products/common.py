"""Peças comuns aos casos de uso do cadastro."""

from dataclasses import dataclass
from datetime import UTC, datetime

from luzometro_api.application.ports import PhotoLibrary, ProductRepository
from luzometro_api.domain.errors import DuplicateProductLinkError, ProductNotFoundError
from luzometro_api.domain.images import SUGGESTED_PHOTO_BYTES, photo_name
from luzometro_api.domain.products import Product


def utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class SavedProduct:
    product: Product
    warnings: tuple[str, ...] = ()


def get_or_fail(products: ProductRepository, product_id: int) -> Product:
    product = products.get(product_id)
    if product is None:
        raise ProductNotFoundError(f"Não existe produto com o número {product_id}.")
    return product


def ensure_unique_url(products: ProductRepository, url: str, own_id: int | None = None) -> None:
    other = products.find_by_url(url)
    if other is not None and other.id != own_id:
        raise DuplicateProductLinkError(f"O produto {other.id} já usa esse link.")


def next_position(products: ProductRepository) -> int:
    return max((p.position for p in products.list_all()), default=-1) + 1


def store_photo(photos: PhotoLibrary, content: bytes) -> tuple[str, tuple[str, ...]]:
    """Valida e guarda a foto. Devolve o nome e os avisos (foto pesada)."""
    name = photo_name(content)
    photos.save_photo(name, content)
    if len(content) > SUGGESTED_PHOTO_BYTES:
        warning = (
            f"A foto tem {len(content) // 1024} KB; a sugestão é até "
            f"{SUGGESTED_PHOTO_BYTES // 1024} KB, para a página abrir rápido no celular."
        )
        return name, (warning,)
    return name, ()


def discard_if_unused(photos: PhotoLibrary, products: ProductRepository, name: str) -> None:
    """Fotos têm nome pelo conteúdo, então dois produtos podem dividir uma."""
    if not any(p.photo == name for p in products.list_all()):
        photos.delete_photo(name)
