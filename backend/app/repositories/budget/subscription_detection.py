"""Lecture des dépenses pour repérer les abonnements jamais confirmés (`services/budget/subscription_detection.py`)."""
from collections.abc import Collection
from datetime import datetime

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.domain.subscriptions import SAVINGS_CATEGORIES
from app.models.account import Account
from app.models.category import Category
from app.models.investment_transaction import InvestmentTransaction
from app.models.merchant import Merchant
from app.models.recurring_decision import RecurringDecision
from app.models.recurring_transaction import RecurringTransaction
from app.models.transaction import Transaction
from app.repositories.comptes.balances import own_account
from app.repositories.types import Rows


def lock_account(db: Session, account_id: int) -> bool:
    """Prend le verrou d'écriture sur le compte (mise à jour neutre), rendu au commit. False s'il n'existe pas."""
    return db.query(Account).filter(Account.id == account_id).update(
        {Account.active: Account.active}, synchronize_session=False) == 1


def free_payments(db: Session, since: datetime, until: datetime, account_id: int | None) -> Rows:
    """Sorties de mes comptes actifs dans [since, until[, rattachées à aucune récurrence. Hors virements, épargne,
    dépenses entièrement remboursées et doublons possibles d'une saisie."""
    query = (
        db.query(
            Transaction.id, Transaction.account_id, Transaction.date, Transaction.merchant, Transaction.original_merchant,
            Transaction.amount, Transaction.original_amount, Transaction.currency, Transaction.category_id,
            Transaction.is_subscription_ignored, Account.currency.label("account_currency"),
            Account.name.label("account_name"), Category.name.label("category_name"), Merchant.name.label("merchant_name"),
        )
        .join(Account, Transaction.account_id == Account.id)
        .outerjoin(Category, Transaction.category_id == Category.id)
        .outerjoin(Merchant, Transaction.merchant_id == Merchant.id)
        .filter(
            own_account(), Account.active.is_(True),
            Transaction.type == "Sortie", Transaction.date >= since, Transaction.date < until,
            Transaction.recurring_transaction_id.is_(None), Transaction.is_transfer.is_(False),
            Transaction.possible_duplicate_of_id.is_(None),
            Transaction.reimbursement_offset < Transaction.amount - 0.005,
            or_(Category.name.is_(None), Category.name.notin_(SAVINGS_CATEGORIES)),
        )
        .order_by(Transaction.date, Transaction.id)
    )
    if account_id is not None:
        query = query.filter(Transaction.account_id == account_id)
    rows: Rows = query.all()
    return rows


def refused_payments(db: Session) -> Rows:
    """Libellés et montants déjà écartés par un « non », sans limite de date."""
    rows: Rows = db.query(
        Transaction.account_id, Transaction.merchant, Transaction.original_merchant, Transaction.amount,
        Transaction.original_amount, Transaction.currency, Account.currency.label("account_currency"),
    ).join(Account, Transaction.account_id == Account.id).filter(
        own_account(), Transaction.is_subscription_ignored.is_(True)).distinct().all()
    return rows


def expense_rules(db: Session) -> Rows:
    rows: Rows = db.query(
        RecurringTransaction.id, RecurringTransaction.account_id, RecurringTransaction.name, RecurringTransaction.amount,
        RecurringTransaction.currency, RecurringTransaction.frequency, RecurringTransaction.day_of_month,
        RecurringTransaction.start_date, RecurringTransaction.is_active,
    ).join(Account, RecurringTransaction.account_id == Account.id).filter(
        own_account(), RecurringTransaction.type == "Sortie").all()
    return rows


def confirmed_labels(db: Session) -> Rows:
    rows: Rows = db.query(RecurringDecision.recurring_transaction_id, RecurringDecision.label_key).filter(
        RecurringDecision.accepted.is_(True)).all()
    return rows


def credits(db: Session, amounts: Collection[float], since: datetime) -> Rows:
    """Entrées et versements de ces montants sur mes comptes : contreparties possibles d'un virement non relié."""
    cents = {round(amount, 2) for amount in amounts}
    entrees: Rows = db.query(Transaction.account_id, Transaction.date, Transaction.amount).join(
        Account, Transaction.account_id == Account.id).filter(
        own_account(), Transaction.type == "Entree", Transaction.date >= since, Transaction.amount.in_(cents)).all()
    versements: Rows = db.query(
        InvestmentTransaction.account_id, InvestmentTransaction.date, InvestmentTransaction.amount).join(
        Account, InvestmentTransaction.account_id == Account.id).filter(
        own_account(), InvestmentTransaction.type == "versement", InvestmentTransaction.date >= since,
        InvestmentTransaction.amount.in_(cents)).all()
    return [*entrees, *versements]


def transactions(db: Session, ids: Collection[int]) -> list[Transaction]:
    return db.query(Transaction).filter(Transaction.id.in_(ids)).all()
