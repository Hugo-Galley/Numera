"""Requêtes des rapports : flux du money-flow, nœuds du Sankey, soldes et récurrences de la projection de trésorerie."""
from datetime import datetime

from sqlalchemy import ColumnElement, func
from sqlalchemy.orm import Session

from app.models.account import Account
from app.models.category import Category
from app.models.investment_transaction import InvestmentTransaction
from app.models.transaction import Transaction
from app.repositories.analytics.budget import INVESTMENT_CATEGORIES
from app.repositories.analytics.common import (
    NET_AMOUNT,
    budget_versement_ids,
    category_lines,
    flow_day,
    income_criterion,
    own_investment_amount,
)
from app.repositories.comptes.balances import own_account
from app.repositories.types import QueryT, Rows


def _scope(query: QueryT, account_id: int | None, tr_accounts: set[int], *extra: ColumnElement[bool]) -> QueryT:
    """Un compte, ou courant/épargne hors tickets restaurant (plus d'éventuels critères de la vue globale)."""
    if account_id:
        return query.filter(Transaction.account_id == account_id)
    query = query.filter(Account.type.in_(["courant", "epargne"]), own_account(), *extra)
    if tr_accounts:
        query = query.filter(Transaction.account_id.notin_(tr_accounts))
    return query


def money_flow_rows(db: Session, start: datetime, end: datetime, account_id: int | None, tr_accounts: set[int]) -> Rows:
    """(Transaction, nom de catégorie, devise du compte) hors virements."""
    query = (
        db.query(Transaction, Category.name.label("cat_name"), Account.currency.label("acc_currency"))
        .join(Account, Transaction.account_id == Account.id)
        .outerjoin(Category, Transaction.category_id == Category.id)
        .filter(Transaction.date >= start, Transaction.date < end)
        .filter(Transaction.is_transfer == False)
    )
    return _scope(query, account_id, tr_accounts).all()


def budget_versements(db: Session, start: datetime, end: datetime) -> Rows:
    """(montant, devise, date, nom du compte) des versements alimentés par un virement interne lié."""
    return (
        db.query(InvestmentTransaction.amount, Account.currency, InvestmentTransaction.date, Account.name)
        .join(Account, InvestmentTransaction.account_id == Account.id)
        .filter(
            InvestmentTransaction.type == "versement",
            InvestmentTransaction.date >= start,
            InvestmentTransaction.date < end,
            InvestmentTransaction.id.in_(budget_versement_ids(db)),
            own_account(),
        )
        .all()
    )


def sankey_expense_rows(db: Session, start: datetime, end: datetime, account_id: int | None, tr_accounts: set[int]) -> Rows:
    """(Category | None, devise, jour, total) des dépenses hors Investissement/Epargne (traités à part)."""
    lines = category_lines()
    query = (
        db.query(Category, Account.currency, flow_day(Transaction.date),
                 func.coalesce(func.sum(lines.c.net_amount), 0.0).label("total"))
        .select_from(Transaction)
        .join(lines, lines.c.transaction_id == Transaction.id)
        .join(Account, Transaction.account_id == Account.id)
        .outerjoin(Category, lines.c.category_id == Category.id)
        .filter(
            Transaction.date >= start,
            Transaction.date < end,
            Transaction.type == "Sortie",
            Transaction.is_transfer == False,
            func.coalesce(Category.name, "").notin_(INVESTMENT_CATEGORIES),
        )
    )
    return _scope(query, account_id, tr_accounts).group_by(Category.id, Account.currency, "day").all()


def sankey_income_rows(db: Session, start: datetime, end: datetime, account_id: int | None, tr_accounts: set[int]) -> Rows:
    """(Category | None, devise, total) des revenus (Solde Initial exclu : base du solde, pas un revenu)."""
    query = (
        db.query(Category, Account.currency, flow_day(Transaction.date),
                 func.coalesce(func.sum(NET_AMOUNT), 0.0).label("total"))
        .join(Account, Transaction.account_id == Account.id)
        .outerjoin(Category, Transaction.category_id == Category.id)
        .filter(
            Transaction.date >= start,
            Transaction.date < end,
            Transaction.type.in_(["Entree", "Interets"]),
            Transaction.is_transfer == False
        )
    )
    return _scope(query, account_id, tr_accounts, income_criterion(db)).group_by(Category.id, Account.currency, "day").all()


def dividend_rows(db: Session, start: datetime, end: datetime, account_id: int | None) -> Rows:
    amount = InvestmentTransaction.amount if account_id else own_investment_amount()
    query = db.query(Account.currency, flow_day(InvestmentTransaction.date), func.sum(amount).label("total")).join(
        Account, InvestmentTransaction.account_id == Account.id
    ).filter(
        InvestmentTransaction.type == "dividende",
        InvestmentTransaction.date >= start,
        InvestmentTransaction.date < end
    )
    query = query.filter(InvestmentTransaction.account_id == account_id) if account_id else query.filter(own_account())
    rows: Rows = query.group_by(Account.currency, "day").all()
    return rows


# --- Projection de trésorerie ---

def get_account(db: Session, account_id: int) -> Account | None:
    return db.query(Account).filter(Account.id == account_id).first()


def last_occurrence(db: Session, recurring_id: int) -> datetime | None:
    latest: datetime | None = (
        db.query(func.max(Transaction.date)).filter(Transaction.recurring_transaction_id == recurring_id).scalar()
    )
    return latest


def last_occurrences(db: Session, recurring_ids: list[int]) -> dict[int, datetime]:
    """Date de la dernière transaction générée par chaque récurrence, en une requête groupée."""
    if not recurring_ids:
        return {}
    rows = (db.query(Transaction.recurring_transaction_id, func.max(Transaction.date))
            .filter(Transaction.recurring_transaction_id.in_(recurring_ids))
            .group_by(Transaction.recurring_transaction_id))
    return {recurring_id: latest for recurring_id, latest in rows if recurring_id is not None}


def upcoming_transactions(db: Session, account_id: int | None, excluded_account_ids: set[int],
                          start: datetime, end: datetime) -> list[Transaction]:
    """Transactions saisies dans le futur, de `start` (inclus) à `end` (exclu), du compte, ou des comptes actifs à soi."""
    query = (
        db.query(Transaction).join(Account, Account.id == Transaction.account_id)
        .filter(Account.active.is_(True), Transaction.date >= start, Transaction.date < end,
                Transaction.type != "Solde Initial")
    )
    if account_id:
        query = query.filter(Transaction.account_id == account_id)
    else:
        query = query.filter(own_account(), Transaction.account_id.notin_(excluded_account_ids))
    return query.order_by(Transaction.date.asc(), Transaction.id.asc()).all()
