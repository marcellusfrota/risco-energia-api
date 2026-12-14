"""Categorias da vitrine: lista fixa, filtro só com as que têm produto."""

import pytest

from luzometro_api.domain.categories import CATEGORIES, categories_in_use, check_category
from luzometro_api.domain.errors import InvalidProductError
from luzometro_api.domain.products import Product, build_showcase
from luzometro_fakes import NOW


def _product(id_: int, category: str, *, active: bool = True) -> Product:
    return Product(id_, "T", "Loja", f"https://x/{id_}", "a.webp", category, id_, active, NOW, NOW)


def test_known_category_is_trimmed() -> None:
    assert check_category(" energia-solar ") == "energia-solar"


@pytest.mark.parametrize("slug", ["", "alimentos", "Energia solar", "ENERGIA-SOLAR"])
def test_unknown_category_is_refused(slug: str) -> None:
    with pytest.raises(InvalidProductError, match="climatizacao"):
        check_category(slug)


def test_slugs_are_unique_and_short() -> None:
    slugs = [c.slug for c in CATEGORIES]
    assert len(set(slugs)) == len(slugs) == 5
    assert all(len(s) <= 32 for s in slugs)


def test_in_use_keeps_the_list_order_and_drops_unknown() -> None:
    used = categories_in_use(["protecao", "fora-da-lista", "energia-solar", "protecao"])
    assert [c.slug for c in used] == ["energia-solar", "protecao"]


def test_showcase_lists_only_categories_of_visible_products() -> None:
    showcase = build_showcase(
        [
            _product(1, "climatizacao"),
            _product(2, "energia-de-reserva"),
            _product(3, "protecao", active=False),
        ],
        None,
    )
    assert [p.category for p in showcase.products] == ["climatizacao", "energia-de-reserva"]
    assert [c.label for c in showcase.categories] == ["Energia de reserva", "Climatização"]
