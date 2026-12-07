"""Conexão com o banco. A URL vem da configuração (`LUZOMETRO_DATABASE_URL`): SQLite no
desenvolvimento, o banco oficial em produção, sem mudar o código (D-039). Na Lambda (D-040),
um SQLite só de leitura, copiado do bucket."""

import sqlite3
from pathlib import Path

from sqlalchemy import Engine, create_engine, make_url
from sqlalchemy.pool import NullPool

_IN_MEMORY = {None, "", ":memory:"}


def create_database_engine(url: str) -> Engine:
    """Cria o motor. No SQLite em arquivo, cria também a pasta do banco."""
    parsed = make_url(url)
    if parsed.get_backend_name() == "sqlite" and parsed.database not in _IN_MEMORY:
        Path(str(parsed.database)).parent.mkdir(parents=True, exist_ok=True)
    return create_engine(parsed, pool_pre_ping=True)


def describe_database(url: str) -> str:
    """A URL para os logs, sem a senha."""
    return make_url(url).render_as_string(hide_password=True)


def sqlite_file(url: str) -> Path:
    """O arquivo de um SQLite em disco.

    Raises:
        ValueError: a URL não é de um SQLite em arquivo.
    """
    parsed = make_url(url)
    if parsed.get_backend_name() != "sqlite" or parsed.database in _IN_MEMORY:
        raise ValueError(f"esperava um SQLite em arquivo, não {describe_database(url)}")
    return Path(str(parsed.database))


def create_readonly_engine(path: Path) -> Engine:
    """SQLite só de leitura, com uma conexão nova a cada uso (`NullPool`): depois que o arquivo
    é trocado, a próxima consulta já lê o novo. Sem o arquivo, a consulta falha."""
    uri = f"{path.resolve().as_uri()}?mode=ro"

    def connect() -> sqlite3.Connection:
        return sqlite3.connect(uri, uri=True, check_same_thread=False)

    return create_engine("sqlite://", creator=connect, poolclass=NullPool)
