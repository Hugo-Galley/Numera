"""Écriture par le MCP : droit du token (`mcp_tokens.can_write`) et journal (`agent_edits`, `agent_edit_changes`)

Revision ID: c9e2a7f4d1b6
Revises: a4e7c1d95b30
Create Date: 2026-12-27 10:00:00

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "c9e2a7f4d1b6"
down_revision: str | Sequence[str] | None = "a4e7c1d95b30"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _tables() -> set[str]:
    return set(sa.inspect(op.get_bind()).get_table_names())


def _columns(table: str) -> set[str]:
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)}


def upgrade() -> None:
    # Base créée par create_all : tables et colonne déjà là
    if "can_write" not in _columns("mcp_tokens"):
        with op.batch_alter_table("mcp_tokens") as batch:
            batch.add_column(sa.Column("can_write", sa.Boolean(), server_default="0", nullable=False))
    if "agent_edits" not in _tables():
        op.create_table(
            "agent_edits",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("token_id", sa.Integer(), nullable=False),
            sa.Column("token_name", sa.String(length=100), nullable=False),
            sa.Column("action", sa.String(length=40), nullable=False),
            sa.Column("subject", sa.String(length=255), nullable=True),
            sa.Column("touched_transactions", sa.Integer(), nullable=False),
            sa.Column("undone_at", sa.DateTime(), nullable=True),
            sa.Column("restored_rows", sa.Integer(), nullable=True),
            sa.Column("skipped_rows", sa.Integer(), nullable=True),
        )
        op.create_index("ix_agent_edits_created_at", "agent_edits", ["created_at"])
    if "agent_edit_changes" not in _tables():
        op.create_table(
            "agent_edit_changes",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("edit_id", sa.Integer(), sa.ForeignKey("agent_edits.id", ondelete="CASCADE"), nullable=False),
            sa.Column("entity", sa.String(length=40), nullable=False),
            sa.Column("row_id", sa.Integer(), nullable=False),
            sa.Column("label", sa.String(length=255), nullable=True),
            sa.Column("row_date", sa.DateTime(), nullable=True),
            sa.Column("currency", sa.String(length=3), nullable=True),
            sa.Column("before", sa.JSON(), nullable=True),
            sa.Column("after", sa.JSON(), nullable=False),
        )
        op.create_index("ix_agent_edit_changes_edit_id", "agent_edit_changes", ["edit_id"])


def downgrade() -> None:
    op.drop_table("agent_edit_changes")
    op.drop_table("agent_edits")
    with op.batch_alter_table("mcp_tokens") as batch:
        batch.drop_column("can_write")
