"""Requêtes d'agrégat du budget : flux par devise (vue globale), sommes d'un compte, soldes et alertes."""
from datetime import datetime
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Query, Session, aliased
from sqlalchemy.orm.attributes import InstrumentedAttribute

from app.domain.portfolio import INTEREST_CATEGORIES as DOMAIN_INTEREST_CATEGORIES
from app.models.account import Account
from app.models.category import Category
from app.models.investment_transaction import InvestmentTransaction
from app.models.transaction import Transaction
from app.repositories.analytics.common import NET_AMOUNT, budget_versement_ids, category_lines, income_criterion
from app.repositories.comptes.balances import own_account
from app.repositories.types import QueryT, Rows

INVESTMENT_CATEGORIES = ["Investissement", "Epargne"]
INTEREST_CATEGORIES = sorted(DOMAIN_INTEREST_CATEGORIES)


def _window(query: QueryT, column: InstrumentedAttribute[Any], start: datetime | None, end: datetime) -> QueryT:
    if start:
        query = query.filter(column >= start)
    return query.filter(column < end)


def _exclude(query: QueryT, tr_accounts: set[int]) -> QueryT:
    return query.filter(Transaction.account_id.notin_(tr_accounts)) if tr_accounts else query


def _net_by_currency(db: Session) -> Query[Any]:
    return db.query(
        Account.currency, func.coalesce(func.sum(NET_AMOUNT), 0.0).label("total")
    ).join(Account, Transaction.account_id == Account.id)


# --- Vue globale : flux par devise du compte (courant/épargne, hors tickets restaurant) ---

def income_by_currency(db: Session, start: datetime | None, end: datetime, tr_accounts: set[int]) -> Rows:
    """Revenus au sens de income_criterion (Solde Initial jamais compté)."""
    query = _net_by_currency(db).filter(
        Transaction.type.in_(["Entree", "Interets"]), Transaction.is_transfer == False
    ).filter(Account.type.in_(["courant", "epargne"]), own_account(), income_criterion(db))
    query = _window(_exclude(query, tr_accounts), Transaction.date, start, end)
    return query.group_by(Account.currency).all()


def dividends_total_by_currency(db: Session, start: datetime | None, end: datetime) -> Rows:
    """Dividendes des comptes titres, comptés en revenus."""
    query = db.query(
        Account.currency, func.coalesce(func.sum(InvestmentTransaction.amount), 0.0).label("total")
    ).join(Account, InvestmentTransaction.account_id == Account.id).filter(InvestmentTransaction.type == "dividende", own_account())
    return _window(query, InvestmentTransaction.date, start, end).group_by(Account.currency).all()


def interests_by_currency(db: Session, start: datetime | None, end: datetime, tr_accounts: set[int]) -> Rows:
    """Intérêts (type ou catégorie intérêts/dividendes) des comptes courant/épargne."""
    query = _net_by_currency(db).outerjoin(Category, Transaction.category_id == Category.id).filter(
        ((Transaction.type == "Interets") | (Category.name.in_(INTEREST_CATEGORIES))),
        Transaction.is_transfer == False,
    ).filter(Account.type.in_(["courant", "epargne"]), own_account())
    query = _window(_exclude(query, tr_accounts), Transaction.date, start, end)
    return query.group_by(Account.currency).all()


def dividends_by_currency(db: Session, start: datetime | None, end: datetime) -> Rows:
    """Dividendes des comptes titres, ajoutés aux intérêts."""
    query = db.query(Account.currency, func.sum(InvestmentTransaction.amount)).join(
        Account, InvestmentTransaction.account_id == Account.id
    ).filter(InvestmentTransaction.type == "dividende", InvestmentTransaction.date < end, own_account())
    if start:
        query = query.filter(InvestmentTransaction.date >= start)
    return query.group_by(Account.currency).all()


def expenses_by_currency(db: Session, start: datetime | None, end: datetime, tr_accounts: set[int]) -> Rows:
    query = _net_by_currency(db).filter(
        Transaction.type == "Sortie", Transaction.is_transfer == False
    ).filter(Account.type.in_(["courant", "epargne"]), own_account())
    query = _window(_exclude(query, tr_accounts), Transaction.date, start, end)
    return query.group_by(Account.currency).all()


def categorized_investments_by_currency(db: Session, start: datetime | None, end: datetime, tr_accounts: set[int]) -> Rows:
    """Sorties catégorisées Investissement/Epargne (non consommées)."""
    query = _net_by_currency(db).join(Category, Transaction.category_id == Category.id).filter(
        Transaction.type == "Sortie", Category.name.in_(INVESTMENT_CATEGORIES), Transaction.is_transfer == False
    ).filter(Account.type.in_(["courant", "epargne"]), own_account())
    query = _exclude(_window(query, Transaction.date, start, end), tr_accounts)
    return query.group_by(Account.currency).all()


def budget_versements_by_currency(db: Session, start: datetime | None, end: datetime,
                                  account_id: int | None = None) -> Rows:
    """Versements d'un compte titres, ou (vue globale) ceux alimentés par un compte du budget."""
    query = db.query(
        Account.currency, func.coalesce(func.sum(InvestmentTransaction.amount), 0.0).label("total")
    ).join(Account, InvestmentTransaction.account_id == Account.id).filter(InvestmentTransaction.type == "versement")
    query = _window(query, InvestmentTransaction.date, start, end)
    if account_id:
        query = query.filter(InvestmentTransaction.account_id == account_id)
    else:
        query = query.filter(InvestmentTransaction.id.in_(budget_versement_ids(db)), own_account())
    return query.group_by(Account.currency).all()


SAVINGS_DESTINATION_TYPES = ("epargne", "assurance_vie", "investissement")


def savings_transfers_by_currency(db: Session, start: datetime | None, end: datetime) -> list[tuple[str, float]]:
    """Virements internes nets du courant vers l'épargne, par devise du compte d'épargne.

    Entrée liée sur un compte d'épargne / assurance-vie / titres dont la sortie part d'un compte courant : +montant ;
    sortie liée d'un tel compte vers un compte courant (retour d'épargne) : −montant. Les versements
    (`investment_transactions`) n'y sont pas : ils sont déjà dans `budget_versements_by_currency`.
    """
    source = aliased(Account)
    other = aliased(Transaction)
    totals: dict[str, float] = {}
    for tx_type, sign in (("Entree", 1.0), ("Sortie", -1.0)):
        query = (
            db.query(Account.currency, func.coalesce(func.sum(Transaction.amount), 0.0))
            .join(Account, Transaction.account_id == Account.id)
            .join(other, Transaction.linked_transaction_id == other.id)
            .join(source, other.account_id == source.id)
            .filter(
                Transaction.type == tx_type,
                Transaction.is_transfer == True,
                Account.type.in_(SAVINGS_DESTINATION_TYPES),
                source.type == "courant",
                source.held_for.is_(None),
                own_account(),
            )
        )
        for currency, total in _window(query, Transaction.date, start, end).group_by(Account.currency).all():
            totals[currency] = totals.get(currency, 0.0) + sign * float(total)
    return list(totals.items())


def earliest_transaction_date(db: Session) -> datetime | None:
    """Première transaction de mes comptes (jours du burn rate de la vue globale)."""
    earliest: datetime | None = (
        db.query(func.min(Transaction.date)).join(Account, Transaction.account_id == Account.id).filter(own_account()).scalar()
    )
    return earliest


# --- Vue compte : sommes dans la devise du compte ---

def account_transactions_sum(db: Session, account_id: int, start: datetime | None, end: datetime,
                             types: list[str], investment_categories: bool = False) -> float:
    """Somme nette (hors virements) des transactions d'un compte, éventuellement limitée aux catégories d'investissement."""
    query = db.query(func.coalesce(func.sum(NET_AMOUNT), 0.0))
    if investment_categories:
        query = query.join(Category, Transaction.category_id == Category.id).filter(
            Transaction.account_id == account_id, Transaction.type.in_(types),
            Category.name.in_(INVESTMENT_CATEGORIES), Transaction.is_transfer == False,
        )
    else:
        query = query.filter(
            Transaction.account_id == account_id, Transaction.type.in_(types), Transaction.is_transfer == False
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
        db.query(lines.c.category_id, Account.currency, func.sum(lines.c.net_amount))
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
    query = query.filter(Transaction.account_id == account_id) if account_id else _exclude(query, tr_accounts).filter(own_account())
    return query.group_by(lines.c.category_id, Account.currency).all()


def investment_category(db: Session) -> Category | None:
    return db.query(Category).filter(Category.name == "Investissement").first()
