"""Categoria de cada produto, para os filtros da aba Produtos.

Os produtos já cadastrados entram em "energia-de-reserva"; ajuste cada um com
`luzometro-admin products edit <número> --category ...`. Depois disso a coluna fica sem valor
padrão: produto novo precisa dizer a categoria.

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    with op.batch_alter_table("products") as batch:
        batch.add_column(
            sa.Column(
                "category", sa.String(32), nullable=False, server_default="energia-de-reserva"
            )
        )
    with op.batch_alter_table("products") as batch:
        batch.alter_column("category", server_default=None)


def downgrade() -> None:
    with op.batch_alter_table("products") as batch:
        batch.drop_column("category")
