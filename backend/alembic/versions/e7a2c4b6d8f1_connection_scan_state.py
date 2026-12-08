"""account_connections.scan_state : état du parcours d'une xpub Bitcoin

Revision ID: e7a2c4b6d8f1
Revises: d5e1f3a7b9c2
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "e7a2c4b6d8f1"
down_revision: str | Sequence[str] | None = "d5e1f3a7b9c2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _columns(table: str) -> set[str]:
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)}


def upgrade() -> None:
    if "scan_state" not in _columns("account_connections"):  # base créée par create_all
        with op.batch_alter_table("account_connections") as batch:
            batch.add_column(sa.Column("scan_state", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("account_connections") as batch:
        batch.drop_column("scan_state")
