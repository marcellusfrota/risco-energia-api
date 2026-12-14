"""Produtos cadastrados da vitrine (D-037, D-039). As regras valem para qualquer banco.

A vitrine nunca influencia dados, métodos ou textos de risco (SPECS §2, princípio 9).
"""

from dataclasses import dataclass, replace
from datetime import datetime

from luzometro_api.domain.categories import categories_in_use
from luzometro_api.domain.errors import InvalidProductError
from luzometro_api.domain.showcase import Showcase, ShowcaseItem, is_safe_link

MAX_TITLE_CHARS = 120
MAX_STORE_CHARS = 30
MAX_URL_CHARS = 2048


@dataclass(frozen=True)
class NewProduct:
    title: str
    store: str  # a etiqueta com o nome da loja ("Mercado Livre")
    url: str
    photo: str  # nome do arquivo na biblioteca de fotos
    category: str  # identificador da lista em `categories.py`
    position: int
    active: bool = True


@dataclass(frozen=True)
class Product:
    id: int
    title: str
    store: str
    url: str
    photo: str
    category: str
    position: int
    active: bool
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class ProductChanges:
    """Campos a mudar; `None` mantém o valor atual."""

    title: str | None = None
    store: str | None = None
    url: str | None = None
    photo: str | None = None
    category: str | None = None
    position: int | None = None
    active: bool | None = None

    def apply(self, product: Product, now: datetime) -> Product:
        changed = {k: v for k, v in vars(self).items() if v is not None}
        return replace(product, **changed, updated_at=now)


def clean_text(value: str, field: str, limit: int) -> str:
    """Tira os espaços das pontas e confere o tamanho."""
    text = value.strip()
    if not text:
        raise InvalidProductError(f"{field}: não pode ficar vazio.")
    if len(text) > limit:
        raise InvalidProductError(f"{field}: até {limit} caracteres (tem {len(text)}).")
    return text


def clean_url(url: str) -> str:
    if len(url) > MAX_URL_CHARS or not is_safe_link(url):
        raise InvalidProductError("link: precisa começar com https:// e não ter espaços.")
    return url


def check_position(position: int) -> int:
    if position < 0:
        raise InvalidProductError("posição: precisa ser zero ou mais.")
    return position


def showcase_order(products: list[Product]) -> list[Product]:
    """Ordem da vitrine: posição e, no empate, quem foi cadastrado antes."""
    return sorted(products, key=lambda p: (p.position, p.id))


def build_showcase(products: list[Product], advertiser_form_url: str | None) -> Showcase:
    """A vitrine pública: só os produtos ativos, na ordem da vitrine, e as categorias deles."""
    items = tuple(
        ShowcaseItem(p.title, p.store, p.url, p.photo, p.category)
        for p in showcase_order(products)
        if p.active
    )
    return Showcase(items, categories_in_use(i.category for i in items), advertiser_form_url)
