from collections import Counter
from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Query, Session

from app.domain.csv_import import row_keys
from app.models.category import Category
from app.models.import_log import ImportLog
from app.models.transaction import Transaction


def recent_logs(db: Session, limit: int) -> list[ImportLog]:
    return db.query(ImportLog).order_by(ImportLog.created_at.desc()).limit(limit).all()


def categories_by_name(db: Session) -> dict[str, Category]:
    return {c.name: c for c in db.query(Category).all()}


def _key_rows(db: Session, account_id: int) -> Query[Any]:
    rows: Query[Any] = db.query(
        Transaction.date, Transaction.amount, Transaction.merchant, Transaction.type, Transaction.original_merchant,
        Transaction.original_type, Transaction.import_key, Transaction.bank_merge, Transaction.external_ref)
    return rows.filter(Transaction.account_id == account_id)


def existing_keys(db: Session, account_id: int) -> Counter[str]:
    """Occurrences de chaque clé de doublon déjà présente dans le compte (import idempotent, cf. `row_keys`)."""
    return Counter(key for tx in _key_rows(db, account_id) for key in row_keys(tx))


def keys_by_external_ref(db: Session, account_id: int) -> dict[str, set[str]]:
    """Référence bancaire → clés de doublon de la ligne qui la porte."""
    return {tx.external_ref: row_keys(tx)
            for tx in _key_rows(db, account_id).filter(Transaction.external_ref.is_not(None))}


def initial_balance_date(db: Session, account_id: int) -> datetime | None:
    """Date du Solde Initial du compte, s'il en a un (une base ancienne peut en avoir plusieurs : le plus ancien)."""
    return db.scalar(
        select(func.min(Transaction.date))
        .where(Transaction.account_id == account_id, Transaction.type == "Solde Initial")
    )


def earliest_date(db: Session, account_id: int) -> datetime | None:
    """Date de la plus ancienne transaction du compte."""
    return db.scalar(select(func.min(Transaction.date)).where(Transaction.account_id == account_id))


def add(db: Session, obj: Category | Transaction | ImportLog) -> None:
    db.add(obj)
    db.flush()
