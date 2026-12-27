"""Requêtes d'agrégat des métriques : tags, catégories, marchands, flux d'un compte, kpi-history, timeseries, calendrier."""
from datetime import datetime
from typing import Any

from sqlalchemy import ColumnElement, func, or_
from sqlalchemy.orm import Query, Session
from sqlalchemy.orm.attributes import InstrumentedAttribute

from app.core.time import end_of_today
from app.models.account import Account
from app.models.category import Category
from app.models.investment_transaction import InvestmentTransaction
from app.models.merchant import Merchant
from app.models.salary_config import SalaryConfig
from app.models.salary_month import SalaryMonth
from app.models.tag import Tag, transaction_tags
from app.models.telecommuting_day import TelecommutingDay
from app.models.transaction import Transaction
from app.repositories.analytics.common import (
    NET_AMOUNT,
    budget_versement_ids,
    category_lines,
    flow_day,
    income_criterion,
    interest_criterion,
    not_savings_category,
    own_investment_amount,
    savings_category,
)
from app.repositories.budget.transactions import with_search
from app.repositories.comptes.balances import own_account
from app.repositories.types import QueryT, Rows


def _budget_scope(query: QueryT, account_id: int | None, tr_accounts: set[int]) -> QueryT:
    """Un compte, ou le périmètre du budget (courant/épargne hors tickets restaurant)."""
    if account_id:
        return query.filter(Transaction.account_id == account_id)
    query = query.filter(Account.type.in_(["courant", "epargne"]), own_account())
    if tr_accounts:
        query = query.filter(Transaction.account_id.notin_(tr_accounts))
    return query


def _account_or_own(query: QueryT, column: InstrumentedAttribute[int], account_id: int | None) -> QueryT:
    """Le compte demandé, ou tous les comptes à soi (requête non jointe à `Account`)."""
    if account_id:
        return query.filter(column == account_id)
    return query.join(Account, column == Account.id).filter(own_account())


def tag_spending_rows(db: Session, start: datetime | None, end: datetime, account_id: int | None,
                      tr_accounts: set[int]) -> Rows:
    query = db.query(
        Tag.id,
        Tag.name,
        Tag.color,
        Account.currency,
        flow_day(Transaction.date),
        func.sum(NET_AMOUNT).label("total")
    ).join(transaction_tags, Tag.id == transaction_tags.c.tag_id) \
     .join(Transaction, Transaction.id == transaction_tags.c.transaction_id) \
     .join(Account, Transaction.account_id == Account.id) \
     .filter(Transaction.type == "Sortie", Transaction.is_transfer == False)
    if start:
        query = query.filter(Transaction.date >= start)
    query = query.filter(Transaction.date < end)
    return _budget_scope(query, account_id, tr_accounts).group_by(Tag.id, Account.currency, "day").all()


def category_expense_rows(db: Session, start: datetime, end: datetime, account_id: int | None,
                          tr_accounts: set[int]) -> Rows:
    """(Category | None, devise, total) des sorties, dépenses découpées comprises."""
    lines = category_lines()
    query = (
        db.query(
            Category,
            Account.currency,
            flow_day(Transaction.date),
            func.coalesce(func.sum(lines.c.net_amount), 0.0).label("total"),
        )
        .select_from(Transaction)
        .join(lines, lines.c.transaction_id == Transaction.id)
        .join(Account, Transaction.account_id == Account.id)
        .outerjoin(Category, lines.c.category_id == Category.id)
        .filter(
            Transaction.date >= start,
            Transaction.date < end,
            Transaction.type == "Sortie",
            Transaction.is_transfer == False,
        )
    )
    # Même périmètre que le budget : le total de la répartition doit égaler `depenses_totales`
    return _budget_scope(query, account_id, tr_accounts).group_by(Category.id, Account.currency, "day").all()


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
        .filter(
            Transaction.date < end,
            Transaction.type == "Sortie",
            Transaction.is_transfer == False,
            not_savings_category(),
        )
    )
    return _budget_scope(query, None, tr_accounts).group_by(lines.c.category_id, Account.currency, "day").all()


def merchant_expense_rows(db: Session, start: datetime, end: datetime, account_id: int | None,
                          tr_accounts: set[int]) -> Rows:
    """(marchand canonique ou libellé, devise, total) des sorties hors épargne et investissement."""
    query = (
        db.query(
            func.coalesce(Merchant.name, Transaction.merchant).label("merchant"),
            Account.currency,
            flow_day(Transaction.date),
            func.coalesce(func.sum(NET_AMOUNT), 0.0).label("total"),
        )
        .join(Account, Transaction.account_id == Account.id)
        .outerjoin(Category, Transaction.category_id == Category.id)
        .outerjoin(Merchant, Transaction.merchant_id == Merchant.id)
        .filter(
            Transaction.date >= start,
            Transaction.date < end,
            Transaction.type == "Sortie",
            Transaction.is_transfer == False,
            not_savings_category(),
        )
    )
    query = _budget_scope(query, account_id, tr_accounts)
    return query.group_by(func.coalesce(Merchant.name, Transaction.merchant), Account.currency, "day").all()


# --- Flux d'un compte ---

def get_account(db: Session, account_id: int) -> Account | None:
    return db.query(Account).filter(Account.id == account_id).first()


def flow_by_type(db: Session, account_id: int, start: datetime, end: datetime) -> dict[str, float]:
    rows = (
        db.query(Transaction.type, func.coalesce(func.sum(Transaction.amount), 0.0))
        .filter(
            Transaction.account_id == account_id,
            Transaction.date >= start,
            Transaction.date < end,
            Transaction.is_transfer == False,
            Transaction.type.in_(["Entree", "Interets", "Sortie"]),
        )
        .group_by(Transaction.type)
        .all()
    )
    return {t: float(v) for t, v in rows}


def average_expense(db: Session, account_id: int, start: datetime | None, end: datetime | None,
                    search: str | None = None) -> float:
    """Montant moyen des dépenses du compte (virements exclus) ; `search` : même recherche texte que la liste ;
    `end` (saisi par l'utilisateur) est inclus, une dépense future ne compte jamais (règle 12 : borne
    `end_of_today()` exclusive)."""
    query = db.query(func.coalesce(func.avg(Transaction.amount), 0.0)).filter(
        Transaction.account_id == account_id,
        Transaction.type == "Sortie",
        Transaction.is_transfer == False,
        Transaction.date < end_of_today(),
    )
    if start is not None:
        query = query.filter(Transaction.date >= start)
    if end is not None:
        query = query.filter(Transaction.date <= end)
    if search:
        query = with_search(query, search)
    return float(query.scalar() or 0.0)


# --- kpi-history (une requête par famille, groupée par mois budgétaire `label`) ---

def accounts_by_ids(db: Session, ids: list[int]) -> dict[int, Account]:
    return {acc.id: acc for acc in db.query(Account).filter(Account.id.in_(ids)).all()} if ids else {}


def account_currencies(db: Session) -> set[str]:
    """Devises de tous les comptes (une requête)."""
    return {(currency or "EUR").upper() for (currency,) in db.query(Account.currency).distinct()}


def has_activity(db: Session, account_id: int | None) -> bool:
    """Au moins une transaction ou une opération de placement (un compte titres n'a souvent que les secondes)."""
    return any(
        _account_or_own(db.query(model.id), model.account_id, account_id).first() is not None
        for model in (Transaction, InvestmentTransaction)
    )


def kpi_transaction_rows(db: Session, label: ColumnElement[Any], start: datetime, end: datetime, account_id: int | None,
                         tr_accounts: set[int]) -> Rows:
    """(mois, devise, type, total) hors virements ; une entrée n'est un revenu que selon income_criterion."""
    query: Query[Any] = db.query(
        label, Account.currency, flow_day(Transaction.date), Transaction.type, func.coalesce(func.sum(NET_AMOUNT), 0.0).label("total")
    ).select_from(Transaction).join(Account, Transaction.account_id == Account.id).filter(
        Transaction.date >= start, Transaction.date < end,
        Transaction.is_transfer == False,
    )
    if not account_id:
        query = query.filter(or_(Transaction.type == "Sortie", income_criterion(db)))
    return _budget_scope(query, account_id, tr_accounts).group_by(label, Account.currency, "day", Transaction.type).all()


def kpi_investment_rows(db: Session, label: ColumnElement[Any], start: datetime, end: datetime, account_id: int | None) -> Rows:
    """(mois, devise, type, total) des dividendes et versements (vue globale : versements du budget ; vue compte : retraits en plus)."""
    amount = InvestmentTransaction.amount if account_id else own_investment_amount()
    query: Query[Any] = db.query(
        label, Account.currency, flow_day(InvestmentTransaction.date), InvestmentTransaction.type,
        func.coalesce(func.sum(amount), 0.0).label("total")
    ).join(Account, InvestmentTransaction.account_id == Account.id).filter(
        InvestmentTransaction.date >= start,
        InvestmentTransaction.date < end,
        InvestmentTransaction.type.in_(["dividende", "versement", "retrait"] if account_id else ["dividende", "versement"])
    )
    if account_id:
        query = query.filter(InvestmentTransaction.account_id == account_id)
    else:
        query = query.filter(or_(
            InvestmentTransaction.type != "versement",
            InvestmentTransaction.id.in_(budget_versement_ids(db)),
        ), own_account())
    return query.group_by(label, Account.currency, "day", InvestmentTransaction.type).all()


def kpi_categorized_investment_rows(db: Session, label: ColumnElement[Any], start: datetime, end: datetime, account_id: int | None,
                                    tr_accounts: set[int]) -> Rows:
    query: Query[Any] = db.query(
        label, Account.currency, flow_day(Transaction.date), func.coalesce(func.sum(NET_AMOUNT), 0.0).label("total")
    ).select_from(Transaction).join(Account, Transaction.account_id == Account.id).join(
        Category, Transaction.category_id == Category.id
    ).filter(
        Transaction.date >= start, Transaction.date < end,
        Transaction.type == "Sortie",
        savings_category(),
        Transaction.is_transfer == False,
    )
    return _budget_scope(query, account_id, tr_accounts).group_by(label, Account.currency, "day").all()


def kpi_category_interest_rows(db: Session, label: ColumnElement[Any], start: datetime, end: datetime, account_id: int | None,
                               tr_accounts: set[int]) -> Rows:
    """Intérêts portés par une catégorie (hors type Interets, déjà compté)."""
    query: Query[Any] = db.query(
        label, Account.currency, flow_day(Transaction.date), func.coalesce(func.sum(NET_AMOUNT), 0.0).label("total")
    ).select_from(Transaction).join(Account, Transaction.account_id == Account.id).join(
        Category, Transaction.category_id == Category.id
    ).filter(
        Transaction.date >= start, Transaction.date < end,
        Transaction.type != "Interets",
        interest_criterion(),
        Transaction.is_transfer == False,
    )
    return _budget_scope(query, account_id, tr_accounts).group_by(label, Account.currency, "day").all()


# --- timeseries ---

def has_activity_in_year(db: Session, year: int, account_id: int | None) -> bool:
    return any(
        _account_or_own(db.query(model.id).filter(func.strftime("%Y", model.date) == str(year)), model.account_id, account_id)
        .first() is not None
        for model in (Transaction, InvestmentTransaction)
    )


def month_income_rows(db: Session, start: datetime, end: datetime, account_id: int | None,
                      tr_accounts: set[int]) -> Rows:
    query = db.query(
        Account.currency, flow_day(Transaction.date), func.coalesce(func.sum(NET_AMOUNT), 0.0).label("total")
    ).join(Account, Transaction.account_id == Account.id).filter(
        Transaction.date >= start,
        Transaction.date < end,
        Transaction.type.in_(["Entree", "Interets"]),
        Transaction.is_transfer == False,  # un virement interne n'est ni un revenu ni une dépense
    )
    if account_id is None:
        query = query.filter(income_criterion(db))
    return _budget_scope(query, account_id, tr_accounts).group_by(Account.currency, "day").all()


def month_expense_rows(db: Session, start: datetime, end: datetime, account_id: int | None,
                       tr_accounts: set[int]) -> Rows:
    query = db.query(
        Account.currency, flow_day(Transaction.date), func.coalesce(func.sum(NET_AMOUNT), 0.0).label("total")
    ).join(Account, Transaction.account_id == Account.id).filter(
        Transaction.date >= start,
        Transaction.date < end,
        Transaction.type == "Sortie",
        Transaction.is_transfer == False,
    )
    return _budget_scope(query, account_id, tr_accounts).group_by(Account.currency, "day").all()


def month_investment_rows(db: Session, start: datetime, end: datetime, type_: str, account_id: int | None) -> Rows:
    amount = InvestmentTransaction.amount if account_id else own_investment_amount()
    query = db.query(
        Account.currency, flow_day(InvestmentTransaction.date),
        func.coalesce(func.sum(amount), 0.0).label("total")
    ).join(Account, InvestmentTransaction.account_id == Account.id).filter(
        InvestmentTransaction.date >= start, InvestmentTransaction.date < end, InvestmentTransaction.type == type_
    )
    query = query.filter(InvestmentTransaction.account_id == account_id) if account_id else query.filter(own_account())
    return query.group_by(Account.currency, "day").all()


def account_transactions(db: Session, account_id: int, before: datetime | None = None) -> list[Transaction]:
    """Transactions du compte par ordre chronologique (strictement avant `before` si donné)."""
    query = db.query(Transaction).filter(Transaction.account_id == account_id)
    if before is not None:
        query = query.filter(Transaction.date < before)
    return query.order_by(Transaction.date.asc(), Transaction.id.asc()).all()


def salary_rows(db: Session, start: datetime, end: datetime, account_id: int | None) -> Rows:
    """Entrées de catégorie de rôle `salaire`, par devise."""
    query = (
        db.query(Account.currency, flow_day(Transaction.date), func.coalesce(func.sum(Transaction.amount), 0.0).label("total"))
        .join(Account, Transaction.account_id == Account.id)
        .join(Category, Transaction.category_id == Category.id)
        .filter(
            Transaction.date >= start,
            Transaction.date < end,
            Category.role == "salaire",
            Transaction.type == "Entree",
        )
        .group_by(Account.currency, "day")
    )
    query = query.filter(own_account()) if account_id is None else query.filter(Transaction.account_id == account_id)
    return query.all()


# --- calendrier ---

def transactions_between(db: Session, start: datetime, end: datetime, account_id: int | None,
                         tr_accounts: set[int]) -> list[Transaction]:
    """Transactions du compte, ou de mes comptes actifs hors tickets restaurant."""
    query = db.query(Transaction).filter(Transaction.date >= start, Transaction.date < end)
    query = _account_or_own(query, Transaction.account_id, account_id)
    if not account_id:
        query = query.filter(Account.active.is_(True), Transaction.account_id.notin_(tr_accounts))
    return query.all()


def investment_transactions_between(db: Session, start: datetime, end: datetime,
                                    account_id: int | None) -> list[InvestmentTransaction]:
    query = db.query(InvestmentTransaction).filter(InvestmentTransaction.date >= start, InvestmentTransaction.date < end)
    query = _account_or_own(query, InvestmentTransaction.account_id, account_id)
    return (query if account_id else query.filter(Account.active.is_(True))).all()


def salary_config_for_recurring(db: Session, recurring_id: int) -> SalaryConfig | None:
    return db.query(SalaryConfig).filter(
        (SalaryConfig.salary_recurring_id == recurring_id) | (SalaryConfig.ticket_recurring_id == recurring_id)
    ).first()


def salary_configs_by_recurring(db: Session) -> dict[int, SalaryConfig]:
    """Configuration salaire de chaque récurrence de salaire ou de tickets restaurant (une requête)."""
    configs: dict[int, SalaryConfig] = {}
    for config in db.query(SalaryConfig).order_by(SalaryConfig.id):
        for recurring_id in (config.salary_recurring_id, config.ticket_recurring_id):
            if recurring_id:
                configs.setdefault(recurring_id, config)
    return configs


def salary_month(db: Session, config_id: int, label: str) -> SalaryMonth | None:
    return db.query(SalaryMonth).filter(
        SalaryMonth.salary_config_id == config_id, SalaryMonth.month_label == label
    ).first()


def telecommuting_count(db: Session, config_id: int, label: str) -> int:
    return db.query(TelecommutingDay).filter(
        TelecommutingDay.salary_config_id == config_id, TelecommutingDay.month_label == label
    ).count()


def all_accounts(db: Session) -> list[Account]:
    return db.query(Account).all()
