"""Categorias da vitrine (aba Produtos), escolhidas com o usuário em 2026-12-14.

A lista é fixa: um erro de digitação no cadastro é recusado, em vez de virar um filtro novo.
As categorias não dependem da cidade nem dos números de risco (SPECS §2, princípio 9).
"""

from collections.abc import Iterable
from dataclasses import dataclass

from luzometro_api.domain.errors import InvalidProductError

MAX_CATEGORY_CHARS = 32


@dataclass(frozen=True)
class Category:
    slug: str  # o que o cadastro grava e o front usa para filtrar
    label: str  # o que o público lê na etiqueta


# Na ordem das etiquetas.
CATEGORIES: tuple[Category, ...] = (
    Category("energia-de-reserva", "Energia de reserva"),
    Category("energia-solar", "Energia solar"),
    Category("climatizacao", "Climatização"),
    Category("eletrodomesticos", "Eletrodomésticos eficientes"),
    Category("protecao", "Proteção dos aparelhos"),
)
CATEGORY_SLUGS: tuple[str, ...] = tuple(c.slug for c in CATEGORIES)


def check_category(slug: str) -> str:
    text = slug.strip()
    if text not in CATEGORY_SLUGS:
        raise InvalidProductError(f"categoria: use uma destas: {', '.join(CATEGORY_SLUGS)}.")
    return text


def categories_in_use(slugs: Iterable[str]) -> tuple[Category, ...]:
    """As categorias que têm produto, na ordem da lista. Uma que saiu da lista não aparece."""
    used = set(slugs)
    return tuple(c for c in CATEGORIES if c.slug in used)
