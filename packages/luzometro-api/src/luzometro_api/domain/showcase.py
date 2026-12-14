"""Vitrine da aba Produtos (D-037). Nunca influencia dados, métodos ou textos de risco."""

import hashlib
import json
import re
from dataclasses import asdict, dataclass

from luzometro_api.domain.categories import Category

# Só o nome do arquivo: sem pastas e sem começar por ponto (mesma regra do pipeline).
_PHOTO_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\.(?:webp|jpe?g|png)", re.IGNORECASE)
_MEDIA_TYPES = {"webp": "image/webp", "jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png"}


def is_valid_photo_name(name: str) -> bool:
    return _PHOTO_NAME.fullmatch(name) is not None


def photo_media_type(name: str) -> str:
    return _MEDIA_TYPES[name.rsplit(".", 1)[-1].lower()]


def is_safe_link(url: str) -> bool:
    """Links vão para `href` no front: só https e sem espaço (nada de `javascript:`)."""
    return (
        url.startswith("https://")
        and len(url) > len("https://")
        and not any(c.isspace() for c in url)
    )


@dataclass(frozen=True)
class ShowcaseItem:
    """O que o público vê de um produto cadastrado."""

    title: str
    store: str
    url: str
    photo: str  # nome do arquivo
    category: str  # identificador; o rótulo vem de `Showcase.categories`


@dataclass(frozen=True)
class Showcase:
    products: tuple[ShowcaseItem, ...]
    categories: tuple[Category, ...]  # só as que têm produto, na ordem das etiquetas
    advertiser_form_url: str | None

    def has_photo(self, name: str) -> bool:
        return any(p.photo == name for p in self.products)


def showcase_version(showcase: Showcase) -> str:
    """Versão (ETag) da vitrine: muda quando muda o que ela mostra, e só então."""
    content = json.dumps(asdict(showcase), ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(content.encode("utf-8")).hexdigest()
