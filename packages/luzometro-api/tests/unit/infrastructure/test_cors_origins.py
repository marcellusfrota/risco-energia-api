"""Validação das origens do CORS."""

import pytest

from luzometro_api.infrastructure.cors_origins import parse_cors_origins


def test_valid_origins_are_normalized_and_deduplicated() -> None:
    raw = " http://localhost:5173 , ,https://Luzometro.ORG,https://luzometro.org,http://[::1]:5173"
    assert parse_cors_origins(raw) == (
        "http://localhost:5173",
        "https://luzometro.org",
        "http://[::1]:5173",
    )


def test_sequences_and_empty_lists_are_accepted() -> None:
    assert parse_cors_origins(["https://a.org"]) == ("https://a.org",)
    assert parse_cors_origins("") == ()


@pytest.mark.parametrize(
    "origin",
    [
        "*",
        "https://*.luzometro.org",
        "https://luzometro.org/",
        "https://luzometro.org/app",
        "https://luzometro.org?x=1",
        "https://luzometro.org#topo",
        "ftp://luzometro.org",
        "luzometro.org",
        "https://usuario:senha@luzometro.org",
        "https://luzometro.org:99999",
    ],
)
def test_invalid_origins_are_refused(origin: str) -> None:
    with pytest.raises(ValueError, match="Origem"):
        parse_cors_origins(f"http://localhost:5173,{origin}")
