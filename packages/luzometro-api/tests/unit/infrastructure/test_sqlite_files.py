"""SQLite da Lambda (só leitura) e cópia do banco para publicar."""

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.exc import OperationalError

from luzometro_api.domain.errors import ProductStoreUnavailableError
from luzometro_api.infrastructure.database.engine import create_readonly_engine, sqlite_file
from luzometro_api.infrastructure.database.export import export_sqlite
from luzometro_api.infrastructure.database.product_repository import SqlProductRepository
from luzometro_db import sqlite_url
from luzometro_fakes import NOBREAK, NOW


def _write(path: Path, value: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as conn:
        conn.execute("create table t (x integer)")
        conn.execute("insert into t values (?)", (value,))
        conn.commit()


def _read(engine: Engine) -> int:
    with engine.connect() as conn:
        return int(conn.execute(text("select x from t")).scalar_one())


def test_sqlite_file(tmp_path: Path) -> None:
    assert sqlite_file(sqlite_url(tmp_path / "a.db")) == tmp_path / "a.db"
    for url in ("sqlite://", "postgresql://usuario:senha@host/banco"):
        with pytest.raises(ValueError, match="SQLite em arquivo"):
            sqlite_file(url)


def test_readonly_engine_reads_refuses_writes_and_sees_replacements(tmp_path: Path) -> None:
    db = tmp_path / "pasta com espaço" / "luzometro.db"
    engine = create_readonly_engine(db)
    with pytest.raises(OperationalError):
        _read(engine)  # sem o arquivo, a consulta falha (a API responde 503)
    _write(db, 1)
    assert _read(engine) == 1
    with pytest.raises(OperationalError, match="readonly"), engine.connect() as conn:
        conn.execute(text("insert into t values (2)"))
    _write(tmp_path / "nova.db", 2)
    (tmp_path / "nova.db").replace(db)
    assert _read(engine) == 2  # a troca do arquivo aparece na consulta seguinte


def test_export_makes_a_readable_copy(engine: Engine, tmp_path: Path) -> None:
    SqlProductRepository(engine).add(NOBREAK, NOW)
    copy = tmp_path / "copia.db"
    copy.write_bytes(export_sqlite(sqlite_url(tmp_path / "banco" / "teste.db")))
    with closing(sqlite3.connect(copy)) as conn:
        assert conn.execute("select count(*) from products").fetchone() == (1,)
        assert conn.execute("PRAGMA journal_mode").fetchone() == ("delete",)


def test_export_failures_are_store_errors(tmp_path: Path) -> None:
    with pytest.raises(ProductStoreUnavailableError):
        export_sqlite(sqlite_url(tmp_path / "nao-existe.db"))
    with pytest.raises(ProductStoreUnavailableError, match="SQLite em arquivo"):
        export_sqlite("sqlite://")
