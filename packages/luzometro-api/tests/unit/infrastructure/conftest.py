"""Banco SQLite temporário, com as migrações aplicadas."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import Engine

from luzometro_api.infrastructure.database.engine import create_database_engine
from luzometro_api.infrastructure.database.migrate import upgrade_database
from luzometro_db import sqlite_url


@pytest.fixture
def engine(tmp_path: Path) -> Iterator[Engine]:
    engine = create_database_engine(sqlite_url(tmp_path / "banco" / "teste.db"))
    upgrade_database(engine)
    yield engine
    engine.dispose()
