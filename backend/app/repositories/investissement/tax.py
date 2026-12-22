"""Lectures de l'enveloppe fiscale : comptes par enveloppe, versements, point zéro."""
from datetime import datetime

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.account import Account
from app.models.balance_snapshot import BalanceSnapshot
from app.models.category import Category
from app.models.investment_transaction import InvestmentTransaction
from app.models.transaction import Transaction
from app.repositories.analytics.common import NET_AMOUNT, income_criterion, ticket_restaurant_account_ids
from app.repositories.comptes.balances import own_account


def contributions(db: Session, account_id: int, tx_type: str, before: datetime, year: int | None = None) -> list[InvestmentTransaction]:
    """Opérations d'un type sur le compte, datées avant `before` (exclu, règle 12) et de l'année `year` si elle est fournie."""
    query = db.query(InvestmentTransaction).filter(
        InvestmentTransaction.account_id == account_id, InvestmentTransaction.type == tx_type, InvestmentTransaction.date < before
    )
    if year is not None:
        query = query.filter(
            InvestmentTransaction.date >= datetime(year, 1, 1), InvestmentTransaction.date < datetime(year + 1, 1, 1)
        )
    return query.all()


def has_zero_point_snapshot(db: Session, account_id: int) -> bool:
    return (
        db.query(BalanceSnapshot.id)
        .filter(BalanceSnapshot.account_id == account_id, BalanceSnapshot.is_zero_point.is_(True))
        .first()
        is not None
    )


def wrapped_accounts(db: Session) -> list[Account]:
    """Comptes actifs rattachés à une enveloppe fiscale."""
    return (
        db.query(Account)
        .filter(Account.tax_wrapper.isnot(None), Account.active.is_(True), own_account())
        .order_by(Account.id.asc())
        .all()
    )


def unwrapped_accounts(db: Session) -> list[Account]:
    """Comptes actifs sans enveloppe fiscale (candidats à une suggestion)."""
    return db.query(Account).filter(Account.tax_wrapper.is_(None), Account.active.is_(True), own_account()).order_by(Account.id).all()


def cto_accounts(db: Session) -> list[Account]:
    return db.query(Account).filter(Account.tax_wrapper == "cto", own_account()).order_by(Account.id.asc()).all()


def income_by_category(db: Session, year: int, before: datetime) -> list[tuple[str | None, str, float]]:
    """Revenus de l'année reçus avant `before` (exclu), par catégorie et devise de compte (nom, devise, montant net).

    Même périmètre que les revenus du budget : comptes courant et épargne à soi, hors tickets restaurant. Les intérêts
    d'une assurance-vie n'en sont donc pas (imposés au rachat seulement)."""
    net = func.sum(NET_AMOUNT)
    rows = (
        db.query(Category.name, Account.currency, net)
        .select_from(Transaction)
        .join(Account, Account.id == Transaction.account_id)
        .outerjoin(Category, Category.id == Transaction.category_id)
        .filter(
            income_criterion(db),
            own_account(),
            Account.type.in_(["courant", "epargne"]),
            Transaction.account_id.notin_(ticket_restaurant_account_ids(db)),
            Transaction.is_transfer.is_(False),
            Transaction.date >= datetime(year, 1, 1),
            Transaction.date < min(datetime(year + 1, 1, 1), before),
        )
        .group_by(Category.name, Account.currency)
        .all()
    )
    return [(name, currency, float(total or 0.0)) for name, currency, total in rows]
