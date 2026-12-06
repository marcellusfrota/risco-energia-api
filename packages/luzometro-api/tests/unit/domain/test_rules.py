"""Regras puras do domínio."""

import pytest

from luzometro_api.domain.municipality import is_municipality_code, name_sort_key
from luzometro_api.domain.showcase import is_safe_link, is_valid_photo_name, photo_media_type


@pytest.mark.parametrize(
    ("code", "ok"),
    [
        ("2304400", True),
        ("230440", False),
        ("23044001", False),
        ("23O4400", False),
        ("²304400", False),
    ],
)
def test_municipality_code_is_seven_ascii_digits(code: str, ok: bool) -> None:
    assert is_municipality_code(code) is ok


def test_alphabetical_order_ignores_accents_and_case() -> None:
    names = ["Acaraú", "Ábaco", "abaiara", "Fortaleza"]
    assert sorted(names, key=name_sort_key) == ["Ábaco", "abaiara", "Acaraú", "Fortaleza"]


@pytest.mark.parametrize("name", ["a.webp", "Nobreak_600-VA.JPG", "x1.jpeg", "y.png"])
def test_valid_photo_names(name: str) -> None:
    assert is_valid_photo_name(name)


@pytest.mark.parametrize(
    "name", ["../a.webp", "a/b.webp", "a\\b.webp", ".a.webp", "a.gif", "a.webp.exe", ""]
)
def test_invalid_photo_names(name: str) -> None:
    assert not is_valid_photo_name(name)


def test_photo_media_type() -> None:
    assert photo_media_type("x.JPG") == "image/jpeg"
    assert photo_media_type("x.webp") == "image/webp"


@pytest.mark.parametrize(
    ("url", "ok"),
    [
        ("https://meli.la/1WqeyNk", True),
        ("javascript:alert(1)", False),
        ("http://meli.la/x", False),
        ("https://", False),
        ("https://a b", False),
    ],
)
def test_only_https_links_are_safe(url: str, ok: bool) -> None:
    assert is_safe_link(url) is ok
