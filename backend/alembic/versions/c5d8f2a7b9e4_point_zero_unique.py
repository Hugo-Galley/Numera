"""balance_snapshots : un seul point zéro par compte (index unique partiel)

Revision ID: c5d8f2a7b9e4
Revises: e1b7c4a9f2d6
Create Date: 2026-12-02 10:00:00.000000

Les doublons hérités sont nettoyés d'abord : seul le point zéro le plus récent (date, puis id) de chaque
compte garde le drapeau, comme le lisent les calculs (`latest_zero_point`) ; les autres relevés restent.
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "c5d8f2a7b9e4"
down_revision: str | Sequence[str] | None = "e1b7c4a9f2d6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

INDEX = "uq_balance_snapshots_zero_point"


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if any(index["name"] == INDEX for index in inspector.get_indexes("balance_snapshots")):
        return  # base créée par create_all
    op.execute(
        "UPDATE balance_snapshots SET is_zero_point = 0 "
        "WHERE is_zero_point = 1 AND id <> ("
        "  SELECT latest.id FROM balance_snapshots AS latest"
        "  WHERE latest.account_id = balance_snapshots.account_id AND latest.is_zero_point = 1"
        "  ORDER BY latest.date DESC, latest.id DESC LIMIT 1)"
    )
    op.create_index(INDEX, "balance_snapshots", ["account_id"], unique=True,
                    sqlite_where=sa.text("is_zero_point = 1"), postgresql_where=sa.text("is_zero_point"))


def downgrade() -> None:
    op.drop_index(INDEX, table_name="balance_snapshots")
