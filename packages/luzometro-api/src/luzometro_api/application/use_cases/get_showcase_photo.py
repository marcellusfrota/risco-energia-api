"""Foto de um produto da vitrine. Só serve fotos de produtos ativos agora."""

from dataclasses import dataclass

from luzometro_api.application.ports import PhotoStore, ProductReader
from luzometro_api.application.snapshot import Versioned
from luzometro_api.domain.errors import PhotoNotFoundError
from luzometro_api.domain.showcase import is_valid_photo_name, photo_media_type


@dataclass(frozen=True)
class Photo:
    name: str
    media_type: str
    content: bytes


class GetShowcasePhoto:
    def __init__(self, products: ProductReader, photos: PhotoStore) -> None:
        self._products = products
        self._photos = photos

    def execute(self, name: str) -> Versioned[Photo]:
        if not is_valid_photo_name(name):
            raise PhotoNotFoundError()
        if not any(p.photo == name for p in self._products.list_active()):
            raise PhotoNotFoundError()
        content = self._photos.read_photo(name)
        if content is None:
            raise PhotoNotFoundError()
        # O nome vem do conteúdo (sha256, domain/images.py): serve de versão.
        return Versioned(Photo(name, photo_media_type(name), content), name)
