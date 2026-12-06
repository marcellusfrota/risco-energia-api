"""Conexão com o banco. A URL vem da configuração (`LUZOMETRO_DATABASE_URL`): SQLite no
desenvolvimento, o banco oficial em produção, sem mudar o código (D-039)."""

from pathlib import Path

from sqlalchemy import Engine, create_engine, make_url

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
