"""Compte : dernière activité distincte de la vérification

`accounts.last_verified_at` était aussi avancée par chaque saisie. Le rappel du tableau de bord lit désormais
`last_activity_at`, reprise de cette date ; `last_verified_at` ne bouge plus que sur une validation explicite.

Revision ID: d8a1f5c3b7e2
Revises: c4e7a2d9f1b6
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "d8a1f5c3b7e2"
down_revision: str | Sequence[str] | None = "c4e7a2d9f1b6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    columns = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("accounts")}
    if "last_activity_at" not in columns:  # sinon : base de create_all
        op.add_column("accounts", sa.Column("last_activity_at", sa.DateTime(), nullable=False,
                                            server_default="1970-01-01 00:00:00"))
    op.execute("UPDATE accounts SET last_activity_at = last_verified_at")


def downgrade() -> None:
    op.drop_column("accounts", "last_activity_at")
