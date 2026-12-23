"""Rapprochement saisie / opération bancaire : fusion, doublon possible, saisie écartée, compteur de synchro

Revision ID: b8d4f2a6c1e9
Revises: a3c7e9b1d5f2
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "b8d4f2a6c1e9"
down_revision: str | Sequence[str] | None = "a3c7e9b1d5f2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

INDEX = "ix_transactions_possible_duplicate_of_id"


def _columns(table: str) -> set[str]:
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)}


def upgrade() -> None:
    if "bank_merge" not in _columns("transactions"):  # base créée par create_all
        with op.batch_alter_table("transactions") as batch:
            batch.add_column(sa.Column("bank_merge", sa.JSON(), nullable=True))
            batch.add_column(sa.Column("possible_duplicate_of_id", sa.Integer(), nullable=True))
            batch.add_column(sa.Column("bank_match_ignored", sa.Boolean(), server_default="0", nullable=False))
            batch.create_foreign_key("fk_tx_possible_duplicate", "transactions", ["possible_duplicate_of_id"], ["id"],
                                     ondelete="SET NULL")
        op.create_index(INDEX, "transactions", ["possible_duplicate_of_id"])
    if "last_merged" not in _columns("bank_links"):
        with op.batch_alter_table("bank_links") as batch:
            batch.add_column(sa.Column("last_merged", sa.Integer(), server_default="0", nullable=False))


def downgrade() -> None:
    with op.batch_alter_table("bank_links") as batch:
        batch.drop_column("last_merged")
    op.drop_index(INDEX, table_name="transactions")
    with op.batch_alter_table("transactions") as batch:
        batch.drop_constraint("fk_tx_possible_duplicate", type_="foreignkey")
        batch.drop_column("bank_match_ignored")
        batch.drop_column("possible_duplicate_of_id")
        batch.drop_column("bank_merge")
