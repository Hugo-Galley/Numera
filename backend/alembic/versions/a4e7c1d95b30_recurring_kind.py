"""recurring_transactions.kind : type choisi, abonnement, investissement ou autre (NULL = déduit)

Revision ID: a4e7c1d95b30
Revises: f3a9c6e2d8b4
Create Date: 2026-12-26 10:00:00

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a4e7c1d95b30"
down_revision: str | Sequence[str] | None = "f3a9c6e2d8b4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _columns(table: str) -> set[str]:
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)}


def upgrade() -> None:
    if "kind" not in _columns("recurring_transactions"):  # base créée par create_all : colonne déjà là
        with op.batch_alter_table("recurring_transactions") as batch:
            batch.add_column(sa.Column("kind", sa.String(length=16), nullable=True))


def downgrade() -> None:
    if "kind" in _columns("recurring_transactions"):
        with op.batch_alter_table("recurring_transactions") as batch:
            batch.drop_column("kind")
