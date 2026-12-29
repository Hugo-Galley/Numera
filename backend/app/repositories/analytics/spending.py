"""Dépenses réelles de tout l'historique, par catégorie ou par marchand (onglets Mois › Catégories et Marchands)."""
from datetime import datetime
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Query, Session

from app.models.account import Account
from app.models.category import Category
from app.models.merchant import Merchant
from app.models.recurring_transaction import RecurringTransaction
from app.models.transaction import Transaction
from app.repositories.analytics.common import NET_AMOUNT, category_lines, not_savings_category
from app.repositories.comptes.balances import own_account
from app.repositories.types import QueryT, Rows


def _real_expenses(query: QueryT, end: datetime, tr_accounts: set[int]) -> QueryT:
    """Périmètre des dépenses réelles du budget (requête jointe à `Account` et `Category`) : mes comptes courants et
    d'épargne hors tickets restaurant, sans virement interne, épargne ni investissement."""
    query = query.filter(
        Transaction.date < end,
        Transaction.type == "Sortie",
        Transaction.is_transfer == False,
        not_savings_category(),
        Account.type.in_(["courant", "epargne"]),
        own_account(),
    )
    return query.filter(Transaction.account_id.notin_(tr_accounts)) if tr_accounts else query


def category_day_rows(db: Session, end: datetime, tr_accounts: set[int]) -> Rows:
    """(category_id, devise, jour, total) des dépenses réelles depuis le début, parts de découpage
    déployées, hors épargne et investissement ; tout l'historique en une requête."""
    lines = category_lines()
    query: Query[Any] = (
        db.query(
            lines.c.category_id.label("category_id"),
            Account.currency,
            func.date(Transaction.date).label("day"),
            func.coalesce(func.sum(lines.c.net_amount), 0.0).label("total"),
        )
        .select_from(Transaction)
        .join(lines, lines.c.transaction_id == Transaction.id)
        .join(Account, Transaction.account_id == Account.id)
        .outerjoin(Category, lines.c.category_id == Category.id)
    )
    return _real_expenses(query, end, tr_accounts).group_by(lines.c.category_id, Account.currency, "day").all()


def merchant_purchase_rows(db: Session, end: datetime, tr_accounts: set[int]) -> Rows:
    """Une ligne par dépense réelle depuis le début (marchand canonique ou libellé, montant net), de la plus ancienne à la plus récente."""
    query: Query[Any] = (
        db.query(
            func.coalesce(Merchant.name, Transaction.merchant).label("merchant"),
            Transaction.merchant.label("label"),
            Transaction.original_merchant,
            func.date(Transaction.date).label("day"),
            Account.currency,
            NET_AMOUNT.label("total"),
            Transaction.recurring_transaction_id,
            Category.role,
            Merchant.icon,
            Merchant.color,
            Category.icon.label("category_icon"),
            Category.color.label("category_color"),
        )
        .select_from(Transaction)
        .join(Account, Transaction.account_id == Account.id)
        .outerjoin(Category, Transaction.category_id == Category.id)
        .outerjoin(Merchant, Transaction.merchant_id == Merchant.id)
    )
    return _real_expenses(query, end, tr_accounts).order_by(Transaction.date, Transaction.id).all()


def recurring_kind_rows(db: Session) -> Rows:
    """Ce qui décide du type de chaque récurrence de mes comptes (`domain/subscriptions.py::resolve_kind`)."""
    return db.query(
        RecurringTransaction.id, RecurringTransaction.kind, RecurringTransaction.type,
        RecurringTransaction.transfer_to_account_id, Category.role,
    ).join(Account, RecurringTransaction.account_id == Account.id).outerjoin(
        Category, RecurringTransaction.category_id == Category.id
    ).filter(own_account()).all()
