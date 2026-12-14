"""Repositório de produtos num SQLite temporário com as migrações aplicadas (D-039)."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import Engine

from luzometro_api.domain.errors import (
    DuplicateProductLinkError,
    ProductNotFoundError,
    ProductStoreUnavailableError,
)
from luzometro_api.domain.products import NewProduct
from luzometro_api.infrastructure.database.engine import create_database_engine
from luzometro_api.infrastructure.database.product_repository import SqlProductRepository
from luzometro_db import sqlite_url

NOW = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)
LINK = "https://loja.example/a"


def _new(url: str = LINK, *, active: bool = True, title: str = "Nobreak") -> NewProduct:
    return NewProduct(
        title=title,
        store="Loja",
        url=url,
        photo="0123456789abcdef.webp",
        category="energia-solar",
        position=0,
        active=active,
    )


@pytest.fixture
def repo(engine: Engine) -> SqlProductRepository:
    return SqlProductRepository(engine)


def test_add_and_read_back(repo: SqlProductRepository) -> None:
    saved = repo.add(_new(), NOW)
    assert saved.id >= 1
    assert (saved.created_at, saved.updated_at) == (NOW, NOW)
    assert repo.get(saved.id) == saved
    assert repo.find_by_url(LINK) == saved
    assert repo.find_by_url("https://loja.example/b") is None
    assert repo.get(saved.id + 1) is None


def test_dates_come_back_in_utc(repo: SqlProductRepository) -> None:
    fortaleza = timezone(timedelta(hours=-3))
    saved = repo.add(_new(), datetime(2026, 12, 5, 9, 0, tzinfo=fortaleza))
    read = repo.get(saved.id)
    assert read is not None
    assert read.created_at == NOW and read.created_at.tzinfo == UTC


def test_naive_dates_are_refused(repo: SqlProductRepository) -> None:
    with pytest.raises(ValueError, match="fuso"):
        repo.add(_new(), datetime(2026, 12, 5, 12, 0))  # sem fuso, de propósito


def test_save_writes_every_field(repo: SqlProductRepository) -> None:
    saved = repo.add(_new(), NOW)
    edited = replace(
        saved,
        title="Outro",
        store="Outra",
        url="https://loja.example/b",
        photo="fedcba9876543210.png",
        position=3,
        active=False,
        updated_at=NOW + timedelta(hours=1),
    )
    assert repo.save(edited) == edited
    assert repo.get(saved.id) == edited
    assert repo.find_by_url(LINK) is None


def test_save_of_a_missing_product(repo: SqlProductRepository) -> None:
    ghost = replace(repo.add(_new(), NOW), id=999)
    with pytest.raises(ProductNotFoundError):
        repo.save(ghost)


def test_lists(repo: SqlProductRepository) -> None:
    shown = repo.add(_new("https://loja.example/a"), NOW)
    hidden = repo.add(_new("https://loja.example/b", active=False), NOW)
    assert repo.list_active() == [shown]
    assert repo.list_all() == [shown, hidden]


def test_delete(repo: SqlProductRepository) -> None:
    saved = repo.add(_new(), NOW)
    repo.delete(saved.id)
    assert repo.get(saved.id) is None
    repo.delete(saved.id)  # apagar de novo não reclama


def test_the_database_refuses_a_repeated_link(repo: SqlProductRepository) -> None:
    first = repo.add(_new(), NOW)
    with pytest.raises(DuplicateProductLinkError, match=str(first.id)):
        repo.add(_new(title="Outro"), NOW)
    other = repo.add(_new("https://loja.example/b"), NOW)
    with pytest.raises(DuplicateProductLinkError):
        repo.save(replace(other, url=LINK))
    assert repo.get(other.id) == other  # nada mudou


def test_database_without_tables_is_unavailable(tmp_path: Path) -> None:
    engine = create_database_engine(sqlite_url(tmp_path / "vazio.db"))
    repo = SqlProductRepository(engine)
    with pytest.raises(ProductStoreUnavailableError):
        repo.list_active()
    with pytest.raises(ProductStoreUnavailableError):
        repo.add(_new(), NOW)
    engine.dispose()
