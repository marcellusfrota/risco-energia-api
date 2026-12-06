"""Configuração da API: variáveis de ambiente com o prefixo `LUZOMETRO_` (ou um `.env`).

Um valor inválido impede a API de subir, com a mensagem do campo. Exemplo em `.env.example`.
"""

from pathlib import Path
from typing import Annotated, Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict
from sqlalchemy import make_url
from sqlalchemy.exc import ArgumentError

from luzometro_api.domain.showcase import is_safe_link
from luzometro_api.infrastructure.cors_origins import parse_cors_origins

# Relativo à pasta de onde a API é iniciada (`api/` no desenvolvimento).
DEFAULT_PUBLICATION_DIR = Path("data/produto/publicacao")
# Banco dos produtos da vitrine e pasta das fotos (D-039), também relativos a `api/`.
DEFAULT_DATABASE_URL = "sqlite:///data/produto/banco/luzometro.db"
DEFAULT_MEDIA_DIR = Path("data/produto/midia")
# Portas do Vite no desenvolvimento.
DEFAULT_CORS_ORIGINS = ("http://localhost:5173", "http://127.0.0.1:5173")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="LUZOMETRO_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        frozen=True,
    )

    publication_dir: Path = DEFAULT_PUBLICATION_DIR
    cors_origins: Annotated[tuple[str, ...], NoDecode] = DEFAULT_CORS_ORIGINS
    docs_enabled: bool = False
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    database_url: str = DEFAULT_DATABASE_URL
    media_dir: Path = DEFAULT_MEDIA_DIR
    advertiser_form_url: str | None = None

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _parse_origins(cls, value: object) -> tuple[str, ...]:
        if isinstance(value, str | list | tuple):
            return parse_cors_origins(value)
        raise ValueError("LUZOMETRO_CORS_ORIGINS precisa ser uma lista separada por vírgula")

    @field_validator("database_url")
    @classmethod
    def _check_database_url(cls, value: str) -> str:
        try:
            make_url(value)
        except ArgumentError as exc:
            raise ValueError(
                "LUZOMETRO_DATABASE_URL precisa ser uma URL de banco, como "
                "sqlite:///data/produto/banco/luzometro.db"
            ) from exc
        return value

    @field_validator("advertiser_form_url", mode="before")
    @classmethod
    def _check_form(cls, value: object) -> object:
        if value in (None, ""):
            return None
        if not isinstance(value, str) or not is_safe_link(value):
            raise ValueError(
                "LUZOMETRO_ADVERTISER_FORM_URL precisa começar com https:// e não ter espaços"
            )
        return value
