"""Clé d'import figée, opérations bancaires supprimées, découvert de départ hors dépenses

- `transactions.import_key` : clé de doublon du relevé ; remplie pour les lignes déjà importées avec leurs valeurs
  actuelles (une correction faite avant cette migration n'est pas connue).
- `deleted_bank_operations` : références que la synchro bancaire ne doit plus recréer.
- Découvert de départ d'un compte relié (sortie « Solde Initial » de la synchro) : n'est plus une dépense.

Revision ID: c4e7a2d9f1b6
Revises: b8d4f2a6c1e9
"""

import json
from collections.abc import Sequence
from datetime import datetime

import sqlalchemy as sa

from alembic import op

revision: str = "c4e7a2d9f1b6"
down_revision: str | Sequence[str] | None = "b8d4f2a6c1e9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _key(date: str | datetime, amount: float, tx_type: str, merchant: str) -> str:
    """Copie figée de `domain/csv_import.py::duplicate_key` au moment de la migration."""
    moment = date if isinstance(date, datetime) else datetime.fromisoformat(str(date))
    return f"{moment.isoformat()}|{float(amount):.4f}|{tx_type}|{merchant}"


def _fill_import_keys(bind: sa.Connection) -> None:
    rows = bind.execute(sa.text(
        "SELECT id, date, amount, type, original_merchant, original_type, bank_merge FROM transactions "
        "WHERE original_merchant IS NOT NULL AND import_key IS NULL")).all()
    updates = []
    for row in rows:
        side = json.loads(row.bank_merge) if isinstance(row.bank_merge, str) else row.bank_merge
        # Ligne fusionnée : `original_merchant` est le libellé de la banque, celui du relevé est dans `bank_merge`
        label = side.get("previous_original_merchant") if side else row.original_merchant
        if label:
            updates.append({"id": row.id, "key": _key(row.date, row.amount, row.original_type or row.type, label)})
    if updates:
        bind.execute(sa.text("UPDATE transactions SET import_key = :key WHERE id = :id"), updates)


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "import_key" not in {c["name"] for c in inspector.get_columns("transactions")}:  # sinon : base de create_all
        op.add_column("transactions", sa.Column("import_key", sa.String(255), nullable=True))
    if not inspector.has_table("deleted_bank_operations"):
        op.create_table(
            "deleted_bank_operations",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("account_id", sa.Integer(), sa.ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False),
            sa.Column("external_ref", sa.String(128), nullable=False),
            sa.Column("deleted_at", sa.DateTime(), nullable=False),
            sa.UniqueConstraint("account_id", "external_ref", name="uq_deleted_bank_operations_ref"),
        )
    _fill_import_keys(bind)
    bind.execute(sa.text(
        "UPDATE transactions SET is_transfer = 1, is_transfer_ignored = 1 "
        "WHERE type = 'Sortie' AND original_merchant = 'Solde Initial' AND note = 'Enable Banking' "
        "AND external_ref IS NULL AND linked_transaction_id IS NULL AND linked_investment_transaction_id IS NULL"))


def downgrade() -> None:
    op.drop_table("deleted_bank_operations")
    op.drop_column("transactions", "import_key")
