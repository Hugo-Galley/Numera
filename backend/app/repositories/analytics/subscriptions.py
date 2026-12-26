"""Requêtes des abonnements : récurrences, abonnements potentiels, total « Abonnement » d'un mois."""
from datetime import datetime

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.account import Account
from app.models.category import Category
from app.models.recurring_transaction import RecurringTransaction
from app.models.transaction import Transaction
from app.repositories.analytics.common import flow_day
from app.repositories.comptes.balances import own_account
from app.repositories.types import Rows


def recurrings(db: Session, account_id: int | None, include_other: bool) -> list[RecurringTransaction]:
    query = db.query(RecurringTransaction)
    if not include_other:
        query = query.filter(RecurringTransaction.type == "Sortie")
    if account_id:
        query = query.filter(RecurringTransaction.account_id == account_id)
    else:
        query = query.join(Account, RecurringTransaction.account_id == Account.id).filter(own_account())
    return query.all()


def last_occurrence(db: Session, recurring_id: int) -> Transaction | None:
    return db.query(Transaction).filter(
        Transaction.recurring_transaction_id == recurring_id
    ).order_by(Transaction.date.desc()).first()


def subscription_category_rows(db: Session, start: datetime, end: datetime, tr_accounts: set[int]) -> Rows:
    """Sorties de catégorie de rôle `abonnement` par devise, hors tickets restaurant."""
    query = (
        db.query(Account.currency, flow_day(Transaction.date), func.coalesce(func.sum(Transaction.amount), 0.0).label("total"))
        .join(Account, Transaction.account_id == Account.id)
        .join(Category, Transaction.category_id == Category.id)
        .filter(
            Transaction.date >= start,
            Transaction.date < end,
            Transaction.type == "Sortie",
            Transaction.is_transfer == False,
            Category.role == "abonnement",
            own_account(),
        )
    )
    if tr_accounts:
        query = query.filter(Transaction.account_id.notin_(tr_accounts))
    return query.group_by(Account.currency, "day").all()
