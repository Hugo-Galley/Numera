"""Règles de catégorisation : sens de l'opération visée

`categorization_rules.direction` : `Entree`, `Sortie`, ou NULL (les deux). Les règles existantes restent à NULL et
gardent leur comportement.

Revision ID: f3a9c6e2d8b4
Revises: e2b8c5d1a9f7
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "f3a9c6e2d8b4"
down_revision: str | Sequence[str] | None = "e2b8c5d1a9f7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    columns = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("categorization_rules")}
    if "direction" not in columns:  # sinon : base de create_all
        op.add_column("categorization_rules", sa.Column("direction", sa.String(length=16), nullable=True))


def downgrade() -> None:
    op.drop_column("categorization_rules", "direction")
