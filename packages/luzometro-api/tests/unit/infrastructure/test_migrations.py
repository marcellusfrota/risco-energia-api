"""Migrações do Alembic: batem com as tabelas declaradas e podem rodar de novo."""

from pathlib import Path

from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from sqlalchemy import Engine

from luzometro_api.infrastructure.database.engine import create_database_engine
from luzometro_api.infrastructure.database.migrate import upgrade_database
from luzometro_api.infrastructure.database.tables import metadata
from luzometro_db import sqlite_url


def test_migrations_match_the_declared_tables(engine: Engine) -> None:
    with engine.connect() as conn:
        differences = compare_metadata(MigrationContext.configure(conn), metadata)
    assert differences == []


def test_upgrade_creates_the_folder_reports_the_revision_and_can_run_again(
    tmp_path: Path,
) -> None:
    engine = create_database_engine(sqlite_url(tmp_path / "nova" / "pasta" / "banco.db"))
    assert (tmp_path / "nova" / "pasta").is_dir()
    first = upgrade_database(engine)
    assert first == "0001"
    assert upgrade_database(engine) == first
    engine.dispose()
