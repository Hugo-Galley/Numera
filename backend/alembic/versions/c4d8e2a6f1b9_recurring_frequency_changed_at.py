"""passage d'un abonnement à l'annuel : `frequency_changed_at` sur `recurring_transactions`

Les prélèvements antérieurs au changement de formule ne servent plus de prix de référence pour la détection
des hausses de prix (un paiement annuel n'est pas une hausse d'une mensualité).

Revision ID: c4d8e2a6f1b9
Revises: f3a9d2c7b1e5
Create Date: 2026-12-06 12:00:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "c4d8e2a6f1b9"
down_revision: str | Sequence[str] | None = "f3a9d2c7b1e5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _columns(table: str) -> set[str]:
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)}


def upgrade() -> None:
    if "frequency_changed_at" not in _columns("recurring_transactions"):  # base créée par create_all
        with op.batch_alter_table("recurring_transactions") as batch:
            batch.add_column(sa.Column("frequency_changed_at", sa.DateTime(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("recurring_transactions") as batch:
        batch.drop_column("frequency_changed_at")
