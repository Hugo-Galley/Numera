"""position détenue pour un tiers : `held_for` et `held_for_quantity` sur `portfolio_holdings`

Les positions d'un compte déjà détenu pour un tiers passent au nom de ce tiers : elles gardent leur propriétaire si
on les reprend dans un compte à soi.

Revision ID: f3a9d2c7b1e5
Revises: b7e2d4f9a1c3
Create Date: 2026-12-06 10:00:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "f3a9d2c7b1e5"
down_revision: str | Sequence[str] | None = "b7e2d4f9a1c3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _columns(table: str) -> set[str]:
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)}


def upgrade() -> None:
    if "held_for" not in _columns("portfolio_holdings"):  # base créée par create_all : colonnes déjà là
        with op.batch_alter_table("portfolio_holdings") as batch:
            batch.add_column(sa.Column("held_for", sa.String(length=60), nullable=True))
            batch.add_column(sa.Column("held_for_quantity", sa.Float(), nullable=True))
    op.execute(
        "UPDATE portfolio_holdings SET held_for = "
        "(SELECT held_for FROM accounts WHERE accounts.id = portfolio_holdings.account_id) "
        "WHERE account_id IN (SELECT id FROM accounts WHERE held_for IS NOT NULL)"
    )


def downgrade() -> None:
    if "held_for" not in _columns("portfolio_holdings"):
        return
    with op.batch_alter_table("portfolio_holdings") as batch:
        batch.drop_column("held_for_quantity")
        batch.drop_column("held_for")
