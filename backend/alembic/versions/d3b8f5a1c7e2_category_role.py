"""categories.role : rôle explicite d'une catégorie, repris des noms que les calculs reconnaissaient

Revision ID: d3b8f5a1c7e2
Revises: c9e2a7f4d1b6
Create Date: 2026-12-27 10:00:00

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "d3b8f5a1c7e2"
down_revision: str | Sequence[str] | None = "c9e2a7f4d1b6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Copie volontaire de `domain/category_roles.py` : une migration ne dépend pas du code applicatif
_EXACT_NAMES = {
    "Investissement": "investissement",
    "Epargne": "epargne",
    "Épargne": "epargne",
    "Abonnement": "abonnement",
    "Interets": "interets",
    "Intérêts": "interets",
    "Intérêt": "interets",
    "Interet": "interets",
    "Dividendes": "interets",
    "Dividende": "interets",
}


def _role(name: str) -> str | None:
    lowered = name.lower()
    if lowered == "salaire":
        return "salaire"
    if lowered.startswith("remboursement"):
        return "remboursement"
    return _EXACT_NAMES.get(name)


def _columns(table: str) -> set[str]:
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)}


def upgrade() -> None:
    if "role" not in _columns("categories"):  # base créée par create_all : colonne déjà là
        with op.batch_alter_table("categories") as batch:
            batch.add_column(sa.Column("role", sa.String(length=20), nullable=True))
    categories = sa.table("categories", sa.column("id", sa.Integer), sa.column("name", sa.String), sa.column("role", sa.String))
    bind = op.get_bind()
    for category_id, name in bind.execute(sa.select(categories.c.id, categories.c.name).where(categories.c.role.is_(None))).all():
        role = _role(name)
        if role:
            bind.execute(categories.update().where(categories.c.id == category_id).values(role=role))


def downgrade() -> None:
    if "role" in _columns("categories"):
        with op.batch_alter_table("categories") as batch:
            batch.drop_column("role")
