"""account connections (synchro crypto)

Revision ID: d5e1f3a7b9c2
Revises: c4d8e2a6f1b9
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "d5e1f3a7b9c2"
down_revision: str | Sequence[str] | None = "c4d8e2a6f1b9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    if sa.inspect(op.get_bind()).has_table("account_connections"):  # base créée par create_all
        return
    op.create_table(
        "account_connections",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("account_id", sa.Integer(), sa.ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("secret", sa.Text(), nullable=False),
        sa.Column("hint", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("last_sync_at", sa.DateTime(), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("account_connections")
