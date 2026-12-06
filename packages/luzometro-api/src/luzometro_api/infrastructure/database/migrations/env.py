"""Ambiente do Alembic: usa a conexão entregue por `migrate.upgrade_database`."""

from alembic import context

from luzometro_api.infrastructure.database.tables import metadata

connection = context.config.attributes.get("connection")
if connection is None:
    raise RuntimeError("Rode as migrações pelo comando `luzometro-admin db upgrade`.")

# `render_as_batch`: no SQLite, mudar uma coluna exige recriar a tabela; o Alembic faz isso.
context.configure(connection=connection, target_metadata=metadata, render_as_batch=True)
with context.begin_transaction():
    context.run_migrations()
