"""Requêtes d'agrégat du budget : flux par devise (vue globale), sommes d'un compte, soldes et alertes."""
from datetime import datetime
from typing import Any

from sqlalchemy import case, func, not_
from sqlalchemy.orm import Query, Session, aliased
from sqlalchemy.orm.attributes import InstrumentedAttribute

from app.domain.category_roles import SAVINGS_ROLES, CategoryRole
from app.models.account import Account
from app.models.category import Category
from app.models.investment_transaction import InvestmentTransaction
from app.models.transaction import Transaction
from app.repositories.analytics.common import (
    NET_AMOUNT,
    budget_versement_ids,
    category_lines,
    flow_day,
    income_criterion,
    interest_criterion,
    opening_overdraft,
    own_investment_amount,
)
from app.repositories.comptes.balances import own_account
from app.repositories.types import QueryT, Rows


def _window(query: QueryT, column: InstrumentedAttribute[Any], start: datetime | None, end: datetime) -> QueryT:
    if start:
        query = query.filter(column >= start)
    return query.filter(column < end)


def _exclude(query: QueryT, tr_accounts: set[int]) -> QueryT:
    return query.filter(Transaction.account_id.notin_(tr_accounts)) if tr_accounts else query


def _net_by_currency(db: Session) -> Query[Any]:
    """Base (`currency`, `day`, `total`) des transactions, à regrouper par devise et par jour."""
    return db.query(
        Account.currency, flow_day(Transaction.date), func.coalesce(func.sum(NET_AMOUNT), 0.0).label("total")
    ).join(Account, Transaction.account_id == Account.id)


# --- Vue globale : flux par devise du compte (courant/épargne, hors tickets restaurant) ---

def income_by_currency(db: Session, start: datetime | None, end: datetime, tr_accounts: set[int]) -> Rows:
    """Revenus au sens de income_criterion (Solde Initial jamais compté)."""
    query = _net_by_currency(db).filter(
        Transaction.type.in_(["Entree", "Interets"]), Transaction.is_transfer == False
    ).filter(Account.type.in_(["courant", "epargne"]), own_account(), income_criterion(db))
    query = _window(_exclude(query, tr_accounts), Transaction.date, start, end)
    return query.group_by(Account.currency, "day").all()


def dividends_by_currency(db: Session, start: datetime | None, end: datetime) -> Rows:
    """Dividendes des comptes titres : des revenus, et des intérêts perçus (ma part d'une position partagée)."""
    query = db.query(
        Account.currency, flow_day(InvestmentTransaction.date),
        func.coalesce(func.sum(own_investment_amount()), 0.0).label("total")
    ).join(Account, InvestmentTransaction.account_id == Account.id).filter(InvestmentTransaction.type == "dividende", own_account())
    return _window(query, InvestmentTransaction.date, start, end).group_by(Account.currency, "day").all()


def interests_by_currency(db: Session, start: datetime | None, end: datetime, tr_accounts: set[int]) -> Rows:
    """Intérêts (type ou catégorie intérêts/dividendes) des comptes courant/épargne."""
    query = _net_by_currency(db).outerjoin(Category, Transaction.category_id == Category.id).filter(
        interest_criterion(), Transaction.is_transfer == False,
    ).filter(Account.type.in_(["courant", "epargne"]), own_account())
    query = _window(_exclude(query, tr_accounts), Transaction.date, start, end)
    return query.group_by(Account.currency, "day").all()


def expenses_by_currency(db: Session, start: datetime | None, end: datetime, tr_accounts: set[int]) -> Rows:
    query = _net_by_currency(db).filter(
        Transaction.type == "Sortie", Transaction.is_transfer == False
    ).filter(Account.type.in_(["courant", "epargne"]), own_account())
    query = _window(_exclude(query, tr_accounts), Transaction.date, start, end)
    return query.group_by(Account.currency, "day").all()


def categorized_investments_by_currency(db: Session, start: datetime | None, end: datetime, tr_accounts: set[int],
                                        roles: tuple[CategoryRole, ...] = SAVINGS_ROLES) -> Rows:
    """Sorties de catégories d'épargne ou d'investissement (non consommées)."""
    query = _net_by_currency(db).join(Category, Transaction.category_id == Category.id).filter(
        Transaction.type == "Sortie", Category.role.in_(roles), Transaction.is_transfer == False
    ).filter(Account.type.in_(["courant", "epargne"]), own_account())
    query = _exclude(_window(query, Transaction.date, start, end), tr_accounts)
    return query.group_by(Account.currency, "day").all()


def budget_versements_by_currency(db: Session, start: datetime | None, end: datetime,
                                  account_id: int | None = None) -> Rows:
    """Versements d'un compte titres, ou (vue globale) ceux alimentés par un compte du budget."""
    query = db.query(
        Account.currency, flow_day(InvestmentTransaction.date),
        func.coalesce(func.sum(InvestmentTransaction.amount), 0.0).label("total")
    ).join(Account, InvestmentTransaction.account_id == Account.id).filter(InvestmentTransaction.type == "versement")
    query = _window(query, InvestmentTransaction.date, start, end)
    if account_id:
        query = query.filter(InvestmentTransaction.account_id == account_id)
    else:
        query = query.filter(InvestmentTransaction.id.in_(budget_versement_ids(db)), own_account())
    return query.group_by(Account.currency, "day").all()


SAVINGS_DESTINATION_TYPES = ("epargne", "assurance_vie", "investissement")


def savings_transfers(db: Session, start: datetime | None, end: datetime) -> Rows:
    """Virements internes entre le courant et l'épargne : (`type`, `account_type`, `name`, `currency`, `day`, `total`).

    `Entree` liée sur un compte d'épargne / assurance-vie / titres dont la sortie part d'un compte courant : aller ;
    `Sortie` liée d'un tel compte vers un compte courant : retour d'épargne. Les versements
    (`investment_transactions`) n'y sont pas : ils sont déjà dans `budget_versements_by_currency`.
    """
    source = aliased(Account)
    other = aliased(Transaction)
    query = (
        db.query(Transaction.type, Account.type.label("account_type"), Account.name, Account.currency, flow_day(Transaction.date),
                 func.coalesce(func.sum(Transaction.amount), 0.0).label("total"))
        .join(Account, Transaction.account_id == Account.id)
        .join(other, Transaction.linked_transaction_id == other.id)
        .join(source, other.account_id == source.id)
        .filter(
            Transaction.type.in_(["Entree", "Sortie"]),
            Transaction.is_transfer == True,
            Account.type.in_(SAVINGS_DESTINATION_TYPES),
            source.type == "courant",
            source.held_for.is_(None),
            own_account(),
        )
    )
    return _window(query, Transaction.date, start, end).group_by(Transaction.type, Account.id, "day").all()


def budget_versements_by_account(db: Session, start: datetime, end: datetime) -> Rows:
    """Versements de `budget_versements_by_currency` (vue globale), par compte : (`name`, `currency`, `day`, `total`)."""
    query = db.query(
        Account.name, Account.currency, flow_day(InvestmentTransaction.date),
        func.coalesce(func.sum(InvestmentTransaction.amount), 0.0).label("total"),
    ).join(Account, InvestmentTransaction.account_id == Account.id).filter(
        InvestmentTransaction.type == "versement", InvestmentTransaction.id.in_(budget_versement_ids(db)), own_account())
    return _window(query, InvestmentTransaction.date, start, end).group_by(Account.id, "day").all()


def account_transfers(db: Session, account_id: int, start: datetime, end: datetime) -> Rows:
    """Virements internes d'un compte, dans sa devise : (`type`, `account_type` et `name` de l'autre compte, `total`).

    `account_type` est NULL quand l'autre compte est détenu pour un tiers ou qu'aucune contrepartie n'est liée."""
    other_tx, bank, broker = aliased(Transaction), aliased(Account), aliased(Account)
    third_party = func.coalesce(bank.held_for, broker.held_for).isnot(None)
    query = (
        db.query(Transaction.type, case((third_party, None), else_=func.coalesce(bank.type, broker.type)).label("account_type"),
                 func.coalesce(bank.name, broker.name).label("name"), func.sum(Transaction.amount).label("total"))
        .outerjoin(other_tx, Transaction.linked_transaction_id == other_tx.id)
        .outerjoin(bank, other_tx.account_id == bank.id)
        .outerjoin(InvestmentTransaction, Transaction.linked_investment_transaction_id == InvestmentTransaction.id)
        .outerjoin(broker, InvestmentTransaction.account_id == broker.id)
        .filter(Transaction.account_id == account_id, Transaction.is_transfer == True,
                Transaction.type.in_(["Entree", "Sortie"]), not_(opening_overdraft()))
    )
    rows: Rows = _window(query, Transaction.date, start, end).group_by(Transaction.type, bank.id, broker.id).all()
    return rows


def earliest_transaction_date(db: Session) -> datetime | None:
    """Première transaction de mes comptes (jours du burn rate de la vue globale)."""
    earliest: datetime | None = (
        db.query(func.min(Transaction.date)).join(Account, Transaction.account_id == Account.id).filter(own_account()).scalar()
    )
    return earliest


# --- Vue compte : sommes dans la devise du compte ---

def account_transactions_sum(db: Session, account_id: int, start: datetime | None, end: datetime,
                             types: list[str], roles: tuple[CategoryRole, ...] | None = None) -> float:
    """Somme nette (hors virements) des transactions d'un compte, éventuellement limitée aux catégories de ces rôles."""
    query = db.query(func.coalesce(func.sum(NET_AMOUNT), 0.0))
    if roles:
        query = query.join(Category, Transaction.category_id == Category.id).filter(
            Transaction.account_id == account_id, Transaction.type.in_(types),
            Category.role.in_(roles), Transaction.is_transfer == False,
        )
    else:
        query = query.filter(
            Transaction.account_id == account_id, Transaction.type.in_(types), Transaction.is_transfer == False
        )
    return float(_window(query, Transaction.date, start, end).scalar() or 0.0)


def account_interest_sum(db: Session, account_id: int, start: datetime | None, end: datetime) -> float:
    """Intérêts reçus sur un compte, même critère que la vue globale."""
    query = db.query(func.coalesce(func.sum(NET_AMOUNT), 0.0)).outerjoin(Category, Transaction.category_id == Category.id).filter(
        Transaction.account_id == account_id, interest_criterion(), Transaction.is_transfer == False
    )
    return float(_window(query, Transaction.date, start, end).scalar() or 0.0)


def account_investment_sum(db: Session, account_id: int, start: datetime | None, end: datetime, type_: str) -> float:
    query = db.query(func.coalesce(func.sum(InvestmentTransaction.amount), 0.0)).filter(
        InvestmentTransaction.account_id == account_id, InvestmentTransaction.type == type_
    )
    return float(_window(query, InvestmentTransaction.date, start, end).scalar() or 0.0)


def latest_balance_rows(db: Session, account_id: int, end: datetime) -> Rows:
    """Dernier solde courant (date max puis id max) du compte, avec son type et sa devise."""
    account_last_tx = (
        db.query(Transaction.account_id.label("account_id"), func.max(Transaction.date).label("max_date"))
        .filter(Transaction.date < end)
        .group_by(Transaction.account_id)
        .subquery()
    )
    latest_tx_ids = (
        db.query(func.max(Transaction.id).label("max_id"))
        .join(
            account_last_tx,
            (Transaction.account_id == account_last_tx.c.account_id) & (Transaction.date == account_last_tx.c.max_date),
        )
        .group_by(Transaction.account_id)
        .subquery()
    )
    return (
        db.query(Account.id, Account.type, Account.currency, func.coalesce(func.sum(Transaction.running_balance), 0.0).label("total"))
        .join(Account, Transaction.account_id == Account.id)
        .join(latest_tx_ids, Transaction.id == latest_tx_ids.c.max_id)
        .filter(Account.id == account_id)
        .group_by(Account.id, Account.type, Account.currency)
        .all()
    )


# --- Alertes de plafonds ---

def capped_categories(db: Session) -> list[Category]:
    return db.query(Category).filter(
        (Category.monthly_limit.isnot(None)) | (Category.annual_limit.isnot(None))
    ).all()


def category_spending_rows(db: Session, start: datetime, end: datetime, account_id: int | None,
                           tr_accounts: set[int]) -> Rows:
    """Dépenses par (catégorie, devise), dépenses découpées comprises (une ligne par part)."""
    lines = category_lines()
    query: Query[Any] = (
        db.query(lines.c.category_id, Account.currency, flow_day(Transaction.date), func.sum(lines.c.net_amount).label("total"))
        .select_from(Transaction)
        .join(lines, lines.c.transaction_id == Transaction.id)
        .join(Account, Transaction.account_id == Account.id)
        .filter(
            Transaction.type == "Sortie",
            Transaction.is_transfer == False,
            Transaction.date >= start,
            Transaction.date < end,
        )
    )
    if account_id:
        query = query.filter(Transaction.account_id == account_id)
    else:  # même périmètre que les dépenses du budget
        query = _exclude(query, tr_accounts).filter(Account.type.in_(["courant", "epargne"]), own_account())
    return query.group_by(lines.c.category_id, Account.currency, "day").all()


def investment_category(db: Session) -> Category | None:
    """Catégorie qui reçoit les versements : la plus ancienne de rôle `investissement`."""
    return db.query(Category).filter(Category.role == "investissement").order_by(Category.id).first()
