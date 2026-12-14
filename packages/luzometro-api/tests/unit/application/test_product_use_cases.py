"""Cadastro de produtos com repositório e fotos em memória."""

import pytest

from luzometro_api.application.use_cases.products.add_product import AddProduct, ProductInput
from luzometro_api.application.use_cases.products.manage_products import (
    ListProducts,
    RemoveProduct,
    SetProductActive,
)
from luzometro_api.application.use_cases.products.update_product import ProductEdit, UpdateProduct
from luzometro_api.domain.errors import (
    DuplicateProductLinkError,
    InvalidPhotoError,
    InvalidProductError,
    ProductNotFoundError,
)
from luzometro_api.domain.images import SUGGESTED_PHOTO_BYTES, photo_name
from luzometro_fakes import NOW, PNG, WEBP, FakePhotos, InMemoryProducts


@pytest.fixture
def repo() -> InMemoryProducts:
    return InMemoryProducts()


@pytest.fixture
def photos() -> FakePhotos:
    return FakePhotos()


def _add(repo: InMemoryProducts, photos: FakePhotos, url: str, photo: bytes = WEBP) -> int:
    data = ProductInput("  Nobreak 600 VA ", "Mercado Livre", url, photo, " energia-de-reserva ")
    return AddProduct(repo, photos, clock=lambda: NOW).execute(data).product.id


def test_add_cleans_text_stores_photo_and_goes_to_the_end(
    repo: InMemoryProducts, photos: FakePhotos
) -> None:
    first = repo.get(_add(repo, photos, "https://meli.la/a"))
    second = repo.get(_add(repo, photos, "https://meli.la/b", PNG))
    assert first is not None and second is not None
    assert (first.title, first.category) == ("Nobreak 600 VA", "energia-de-reserva")
    assert (first.position, second.position) == (0, 1)
    assert set(photos.photos) == {photo_name(WEBP), photo_name(PNG)}


def test_duplicate_link_is_refused(repo: InMemoryProducts, photos: FakePhotos) -> None:
    _add(repo, photos, "https://meli.la/a")
    with pytest.raises(DuplicateProductLinkError, match="produto 1"):
        _add(repo, photos, "https://meli.la/a")


def test_invalid_data_stores_no_photo(repo: InMemoryProducts, photos: FakePhotos) -> None:
    with pytest.raises(InvalidProductError):
        AddProduct(repo, photos).execute(ProductInput("", "Loja", "https://a", WEBP, "protecao"))
    with pytest.raises(InvalidPhotoError):
        AddProduct(repo, photos).execute(
            ProductInput("T", "Loja", "https://a", b"GIF89a", "protecao")
        )
    with pytest.raises(InvalidProductError, match="categoria"):
        AddProduct(repo, photos).execute(ProductInput("T", "Loja", "https://a", WEBP, "alimentos"))
    assert photos.photos == {} and repo.rows == {}


def test_heavy_photo_gives_a_warning(repo: InMemoryProducts, photos: FakePhotos) -> None:
    heavy = WEBP + b"\x00" * SUGGESTED_PHOTO_BYTES
    saved = AddProduct(repo, photos).execute(
        ProductInput("T", "Loja", "https://a", heavy, "protecao")
    )
    assert saved.warnings and "KB" in saved.warnings[0]


def test_update_changes_fields_and_replaces_the_photo(
    repo: InMemoryProducts, photos: FakePhotos
) -> None:
    pid = _add(repo, photos, "https://meli.la/a")
    edit = ProductEdit(title="Nobreak novo", photo=PNG, position=7, category="energia-solar")
    updated = UpdateProduct(repo, photos).execute(pid, edit).product
    assert (updated.title, updated.position, updated.photo) == ("Nobreak novo", 7, photo_name(PNG))
    assert updated.category == "energia-solar"
    assert set(photos.photos) == {photo_name(PNG)}  # a antiga não é usada por ninguém


def test_shared_photo_is_kept(repo: InMemoryProducts, photos: FakePhotos) -> None:
    pid = _add(repo, photos, "https://meli.la/a")
    _add(repo, photos, "https://meli.la/b")  # mesma foto
    UpdateProduct(repo, photos).execute(pid, ProductEdit(photo=PNG))
    RemoveProduct(repo, photos).execute(pid)
    assert photo_name(WEBP) in photos.photos


def test_update_refuses_a_link_of_another_product(
    repo: InMemoryProducts, photos: FakePhotos
) -> None:
    pid = _add(repo, photos, "https://meli.la/a")
    _add(repo, photos, "https://meli.la/b")
    with pytest.raises(DuplicateProductLinkError):
        UpdateProduct(repo, photos).execute(pid, ProductEdit(url="https://meli.la/b"))
    same = UpdateProduct(repo, photos).execute(pid, ProductEdit(url="https://meli.la/a"))
    assert same.product.url == "https://meli.la/a"


def test_hide_show_remove_and_list(repo: InMemoryProducts, photos: FakePhotos) -> None:
    a = _add(repo, photos, "https://meli.la/a")
    b = _add(repo, photos, "https://meli.la/b", PNG)
    assert not SetProductActive(repo).execute(a, active=False).active
    assert [p.id for p in repo.list_active()] == [b]
    RemoveProduct(repo, photos).execute(b)
    assert [p.id for p in ListProducts(repo).execute()] == [a]
    assert photo_name(PNG) not in photos.photos
    with pytest.raises(ProductNotFoundError, match="número 99"):
        SetProductActive(repo).execute(99, active=True)
