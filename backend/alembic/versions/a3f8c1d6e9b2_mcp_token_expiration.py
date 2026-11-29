"""jetons MCP : date d'expiration (expires_at)

Les jetons existants reçoivent une échéance à 90 jours après la migration : ils continuent de
fonctionner, mais n'ouvrent plus un accès sans fin.

Revision ID: a3f8c1d6e9b2
Revises: e1b7c4a9f2d6
Create Date: 2026-11-29 10:00:00.000000

"""
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

import sqlalchemy as sa

from alembic import op

revision: str = "a3f8c1d6e9b2"
down_revision: str | Sequence[str] | None = "e1b7c4a9f2d6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

EXISTING_TOKEN_LIFETIME = timedelta(days=90)


def upgrade() -> None:
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("mcp_tokens")}
    if "expires_at" not in columns:  # base créée par create_all : déjà là
        with op.batch_alter_table("mcp_tokens") as batch:
            batch.add_column(sa.Column("expires_at", sa.DateTime(), nullable=True))
    expires_at = datetime.now(UTC).replace(tzinfo=None) + EXISTING_TOKEN_LIFETIME
    op.get_bind().execute(
        sa.text("UPDATE mcp_tokens SET expires_at = :expires_at WHERE expires_at IS NULL"),
        {"expires_at": expires_at},
    )


def downgrade() -> None:
    with op.batch_alter_table("mcp_tokens") as batch:
        batch.drop_column("expires_at")
