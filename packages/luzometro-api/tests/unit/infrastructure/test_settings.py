"""Configuração por variáveis de ambiente."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from luzometro_api.infrastructure.settings import DEFAULT_CORS_ORIGINS, Settings

ENV = (
    "PUBLICATION_DIR",
    "CORS_ORIGINS",
    "DOCS_ENABLED",
    "LOG_LEVEL",
    "DATABASE_URL",
    "MEDIA_DIR",
    "ADVERTISER_FORM_URL",
)


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ENV:
        monkeypatch.delenv(f"LUZOMETRO_{name}", raising=False)


def test_defaults() -> None:
    settings = Settings(_env_file=None)  # type: ignore[call-arg]
    assert settings.cors_origins == DEFAULT_CORS_ORIGINS
    assert settings.publication_dir == Path("data/produto/publicacao")
    assert not settings.docs_enabled
    assert settings.database_url == "sqlite:///data/produto/banco/luzometro.db"
    assert settings.media_dir == Path("data/produto/midia")
    assert settings.advertiser_form_url is None


def test_values_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LUZOMETRO_CORS_ORIGINS", "https://luzometro.org,https://www.luzometro.org")
    monkeypatch.setenv("LUZOMETRO_DOCS_ENABLED", "true")
    settings = Settings(_env_file=None)  # type: ignore[call-arg]
    assert settings.cors_origins == ("https://luzometro.org", "https://www.luzometro.org")
    assert settings.docs_enabled


def test_wildcard_origin_stops_the_api(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LUZOMETRO_CORS_ORIGINS", "*")
    with pytest.raises(ValidationError, match="curingas"):
        Settings(_env_file=None)  # type: ignore[call-arg]


def test_advertiser_form(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LUZOMETRO_ADVERTISER_FORM_URL", "https://forms.example/anuncie")
    assert Settings(_env_file=None).advertiser_form_url == "https://forms.example/anuncie"  # type: ignore[call-arg]
    monkeypatch.setenv("LUZOMETRO_ADVERTISER_FORM_URL", "")
    assert Settings(_env_file=None).advertiser_form_url is None  # type: ignore[call-arg]


def test_advertiser_form_must_be_https(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LUZOMETRO_ADVERTISER_FORM_URL", "http://forms.example/anuncie")
    with pytest.raises(ValidationError, match="https"):
        Settings(_env_file=None)  # type: ignore[call-arg]


def test_malformed_database_url_stops_the_api(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LUZOMETRO_DATABASE_URL", "banco-sem-esquema")
    with pytest.raises(ValidationError, match="LUZOMETRO_DATABASE_URL"):
        Settings(_env_file=None)  # type: ignore[call-arg]
