"""Migrações do esquema (Alembic), rodadas pelo `luzometro-admin db upgrade`.

Sem `alembic.ini`: a configuração é montada aqui e a conexão vai pronta para o `env.py`.
"""

import logging
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from sqlalchemy import Connection, Engine
from sqlalchemy.exc import OperationalError

from luzometro_api.domain.errors import ProductStoreUnavailableError

logger = logging.getLogger(__name__)

MIGRATIONS_DIR = Path(__file__).with_name("migrations")


def _config(connection: Connection) -> Config:
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    config.attributes["connection"] = connection
    return config


def upgrade_database(engine: Engine) -> str:
    """Cria ou atualiza as tabelas e devolve a revisão em que o banco ficou.

    Raises:
        ProductStoreUnavailableError: o banco não aceitou a conexão (endereço, senha, pasta).
    """
    try:
        with engine.begin() as conn:
            command.upgrade(_config(conn), "head")
            revision = MigrationContext.configure(conn).get_current_revision()
    except OperationalError as exc:  # o detalhe (inclusive de uma migração com defeito) vai ao log
        logger.error("database.upgrade_failed detail=%s", exc.orig)
        raise ProductStoreUnavailableError() from exc
    if revision is None:
        raise RuntimeError("as migrações rodaram, mas o banco ficou sem revisão")
    return revision
