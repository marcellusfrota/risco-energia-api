"""Regras dos produtos e das fotos."""

from datetime import timedelta

import pytest

from luzometro_api.domain.errors import InvalidPhotoError, InvalidProductError
from luzometro_api.domain.images import MAX_PHOTO_BYTES, image_extension, photo_name
from luzometro_api.domain.products import (
    Product,
    ProductChanges,
    check_position,
    clean_text,
    clean_url,
    showcase_order,
)
from luzometro_fakes import JPEG, NOW, PNG, WEBP


def _product(id_: int, position: int) -> Product:
    return Product(
        id_, "T", "Loja", f"https://x/{id_}", "a.webp", "protecao", position, True, NOW, NOW
    )


def test_text_is_trimmed_and_limited() -> None:
    assert clean_text("  Nobreak  ", "título", 120) == "Nobreak"
    with pytest.raises(InvalidProductError, match="título: não pode ficar vazio"):
        clean_text("   ", "título", 120)
    with pytest.raises(InvalidProductError, match="até 5 caracteres"):
        clean_text("123456", "loja", 5)


@pytest.mark.parametrize("url", ["http://meli.la/x", "javascript:alert(1)", "https://a b"])
def test_links_must_be_https(url: str) -> None:
    with pytest.raises(InvalidProductError, match="https://"):
        clean_url(url)


def test_position_cannot_be_negative() -> None:
    with pytest.raises(InvalidProductError):
        check_position(-1)


def test_showcase_order_uses_position_then_id() -> None:
    ordered = showcase_order([_product(3, 1), _product(2, 1), _product(1, 5)])
    assert [p.id for p in ordered] == [2, 3, 1]


def test_changes_touch_only_given_fields() -> None:
    later = NOW + timedelta(hours=1)
    changed = ProductChanges(title="Novo", active=False).apply(_product(1, 0), later)
    assert (changed.title, changed.active, changed.store, changed.updated_at) == (
        "Novo",
        False,
        "Loja",
        later,
    )


@pytest.mark.parametrize(("content", "ext"), [(WEBP, "webp"), (PNG, "png"), (JPEG, "jpg")])
def test_image_type_comes_from_the_bytes(content: bytes, ext: str) -> None:
    assert image_extension(content) == ext
    assert photo_name(content).endswith(f".{ext}")
    assert len(photo_name(content)) == 16 + 1 + len(ext)


def test_same_content_same_name() -> None:
    assert photo_name(WEBP) == photo_name(bytes(WEBP))
    assert photo_name(WEBP) != photo_name(WEBP + b"\x01")


@pytest.mark.parametrize(
    "content", [b"", b"GIF89a" + b"\x00" * 10, b"<svg/>", WEBP[:4] + b"\x00" * (MAX_PHOTO_BYTES)]
)
def test_bad_photos_are_refused(content: bytes) -> None:
    with pytest.raises(InvalidPhotoError):
        photo_name(content)
