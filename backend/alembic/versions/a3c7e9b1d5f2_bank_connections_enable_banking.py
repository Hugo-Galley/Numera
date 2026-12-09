"""Connexion bancaire Enable Banking : sessions, liens de comptes et référence bancaire des transactions

Revision ID: a3c7e9b1d5f2
Revises: e7a2c4b6d8f1
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a3c7e9b1d5f2"
down_revision: str | Sequence[str] | None = "e7a2c4b6d8f1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

INDEX = "uq_transactions_account_external_ref"


def _tables() -> set[str]:
    return set(sa.inspect(op.get_bind()).get_table_names())


def _columns(table: str) -> set[str]:
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)}


def upgrade() -> None:
    tables = _tables()
    if "bank_sessions" not in tables:  # base créée par create_all
        op.create_table(
            "bank_sessions",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("aspsp_name", sa.String(length=120), nullable=False),
            sa.Column("country", sa.String(length=2), nullable=False),
            sa.Column("state", sa.String(length=64), nullable=True, unique=True),
            sa.Column("session_id", sa.String(length=64), nullable=True, unique=True),
            sa.Column("status", sa.String(length=16), nullable=False),
            sa.Column("valid_until", sa.DateTime(), nullable=True),
            sa.Column("accounts_json", sa.Text(), nullable=False),
            sa.Column("renew_session_id", sa.Integer(), nullable=True),
            sa.Column("expiry_warned_at", sa.DateTime(), nullable=True),
            sa.Column("expired_notified_at", sa.DateTime(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )
    if "bank_links" not in tables:
        op.create_table(
            "bank_links",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("account_id", sa.Integer(), sa.ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False,
                      unique=True),
            sa.Column("session_id", sa.Integer(), sa.ForeignKey("bank_sessions.id", ondelete="CASCADE"),
                      nullable=False),
            sa.Column("account_uid", sa.String(length=64), nullable=False, unique=True),
            sa.Column("last_sync_at", sa.DateTime(), nullable=True),
            sa.Column("synced_until", sa.DateTime(), nullable=True),
            sa.Column("last_error", sa.Text(), nullable=True),
            sa.Column("last_imported", sa.Integer(), server_default="0", nullable=False),
            sa.Column("bank_balance", sa.Float(), nullable=True),
            sa.Column("balance_gap", sa.Float(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
        )
        op.create_index("ix_bank_links_session_id", "bank_links", ["session_id"])
    if "external_ref" not in _columns("transactions"):
        with op.batch_alter_table("transactions") as batch:
            batch.add_column(sa.Column("external_ref", sa.String(length=128), nullable=True))
        op.create_index(INDEX, "transactions", ["account_id", "external_ref"], unique=True,
                        sqlite_where=sa.text("external_ref IS NOT NULL"),
                        postgresql_where=sa.text("external_ref IS NOT NULL"))


def downgrade() -> None:
    op.drop_index(INDEX, table_name="transactions")
    with op.batch_alter_table("transactions") as batch:
        batch.drop_column("external_ref")
    op.drop_index("ix_bank_links_session_id", table_name="bank_links")
    op.drop_table("bank_links")
    op.drop_table("bank_sessions")
