"""Réponses oui / non aux récurrences reconnues dans les opérations de la banque

Revision ID: e2b8c5d1a9f7
Revises: d8a1f5c3b7e2
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "e2b8c5d1a9f7"
down_revision: str | Sequence[str] | None = "d8a1f5c3b7e2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

INDEX = "ix_recurring_decisions_recurring_transaction_id"


def upgrade() -> None:
    if sa.inspect(op.get_bind()).has_table("recurring_decisions"):  # base créée par create_all
        return
    op.create_table(
        "recurring_decisions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("recurring_transaction_id", sa.Integer(),
                  sa.ForeignKey("recurring_transactions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("label_key", sa.String(255), nullable=False),
        sa.Column("amount", sa.Float(), nullable=False),
        sa.Column("accepted", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index(INDEX, "recurring_decisions", ["recurring_transaction_id"])


def downgrade() -> None:
    op.drop_index(INDEX, table_name="recurring_decisions")
    op.drop_table("recurring_decisions")
