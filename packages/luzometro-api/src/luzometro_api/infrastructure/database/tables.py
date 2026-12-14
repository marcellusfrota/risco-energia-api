"""Tabelas do banco (SQLAlchemy Core). Toda mudança aqui vem com uma migração em
`migrations/versions/`; o teste `test_migrations.py` confere se as duas batem."""

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Integer,
    MetaData,
    String,
    Table,
    UniqueConstraint,
)

from luzometro_api.domain.categories import MAX_CATEGORY_CHARS
from luzometro_api.domain.products import MAX_STORE_CHARS, MAX_TITLE_CHARS, MAX_URL_CHARS

# Nomes previsíveis para as restrições: as migrações se referem a eles.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}
PHOTO_NAME_CHARS = 64
URL_KEY_CHARS = 64  # sha256 em hexadecimal

metadata = MetaData(naming_convention=NAMING_CONVENTION)

products = Table(
    "products",
    metadata,
    Column("id", Integer, primary_key=True),
    Column("title", String(MAX_TITLE_CHARS), nullable=False),
    Column("store", String(MAX_STORE_CHARS), nullable=False),
    Column("url", String(MAX_URL_CHARS), nullable=False),
    # O link único vale pelo sha256 dele: um índice único sobre 2048 caracteres não cabe em
    # todo banco (no MySQL com utf8mb4, a chave vai até 3072 bytes).
    Column("url_key", String(URL_KEY_CHARS), nullable=False),
    Column("photo", String(PHOTO_NAME_CHARS), nullable=False),
    Column("category", String(MAX_CATEGORY_CHARS), nullable=False),
    Column("active", Boolean, nullable=False),
    Column("position", Integer, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    UniqueConstraint("url_key"),
)
