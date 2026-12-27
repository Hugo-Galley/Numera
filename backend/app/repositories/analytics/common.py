"""Requêtes et expressions SQL partagées par les analytics."""
from datetime import datetime
from typing import Any

from sqlalchemy import ColumnElement, Label, Subquery, and_, case, func, literal_column, or_, select, union_all
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Query, Session
from sqlalchemy.orm.attributes import InstrumentedAttribute
from sqlalchemy.sql.base import ReadOnlyColumnCollection
from sqlalchemy.sql.elements import KeyedColumnElement

from app.core.logging import get_logger
from app.domain.category_roles import SAVINGS_ROLES
from app.domain.currency import sum_eur
from app.models.account import Account
from app.models.balance_snapshot import BalanceSnapshot
from app.models.category import Category
from app.models.investment_transaction import InvestmentTransaction
from app.models.portfolio_holding import PortfolioHolding
from app.models.recurring_transaction import RecurringTransaction
from app.models.transaction import Transaction
from app.models.transaction_split import TransactionSplit
from app.repositories.comptes.balances import own_account

logger = get_logger(__name__)

# Montant « économique » : brut moins la part remboursée (Sortie) ou affectée à une créance (Entree).
# Les KPI de revenus/dépenses l'utilisent ; les flux de trésorerie (soldes, calendrier) restent en brut.
NET_AMOUNT = Transaction.amount - Transaction.reimbursement_offset


# Sous-requête (transaction_id, category_id, net_amount) : colonnes lues par nom, `c` les expose typées.
CategoryLines = Subquery[ReadOnlyColumnCollection[str, KeyedColumnElement[Any]]]


def category_lines() -> CategoryLines:
    """Montants nets par (transaction, catégorie), parts de découpage déployées.

    Une transaction sans découpage donne une ligne (sa catégorie, NET_AMOUNT) ; une dépense
    découpée donne une ligne par part, la part remboursée étant répartie au prorata.
    Joindre sur `transaction_id` et grouper sur `category_id` à la place de `Transaction.category_id`
    pour toute répartition par catégorie : la somme des lignes égale la somme des NET_AMOUNT.
    """
    split_tx_ids = select(TransactionSplit.transaction_id)
    whole = select(
        Transaction.id.label("transaction_id"),
        Transaction.category_id.label("category_id"),
        NET_AMOUNT.label("net_amount"),
    ).where(Transaction.id.notin_(split_tx_ids))
    parts = (
        select(
            TransactionSplit.transaction_id.label("transaction_id"),
            TransactionSplit.category_id.label("category_id"),
            (
                TransactionSplit.amount
                * (literal_column("1.0") - Transaction.reimbursement_offset / Transaction.amount)
            ).label("net_amount"),
        )
        .join(Transaction, Transaction.id == TransactionSplit.transaction_id)
    )
    return union_all(whole, parts).subquery("category_lines")


def flow_day(column: InstrumentedAttribute[datetime]) -> Label[str | None]:
    """Jour du flux (colonne `day`), à ajouter au regroupement par devise : chaque jour a son taux (`FlowRates`).

    NULL sur un compte en euros, qui garde ainsi une seule ligne. La requête doit être jointe à `Account`."""
    return case((Account.currency == "EUR", None), else_=func.date(column)).label("day")


def own_investment_amount() -> ColumnElement[float]:
    """Montant à soi d'une opération d'investissement, pour un total personnel (vue globale).

    Un dividende d'une position partagée avec un tiers compte au prorata de mes parts : même règle que
    `domain/dividends.py::dividend_share`, écrite en SQL. Les autres types, et un titre absent des positions, sont entiers."""
    share = (
        select(case(
            (or_(PortfolioHolding.held_for_quantity.is_(None), PortfolioHolding.quantity <= 0), 0.0),
            (PortfolioHolding.held_for_quantity >= PortfolioHolding.quantity, 0.0),
            else_=1.0 - PortfolioHolding.held_for_quantity / PortfolioHolding.quantity,
        ))
        .where(
            InvestmentTransaction.type == "dividende",
            PortfolioHolding.account_id == InvestmentTransaction.account_id,
            func.upper(PortfolioHolding.ticker) == func.upper(InvestmentTransaction.ticker),
            func.coalesce(PortfolioHolding.held_for, "") != "",
        )
        .limit(1)
        .correlate(InvestmentTransaction)
        .scalar_subquery()
    )
    return InvestmentTransaction.amount * func.coalesce(share, 1.0)


def savings_category() -> ColumnElement[bool]:
    """Catégorie d'épargne ou d'investissement (requête jointe à `Category`)."""
    return func.coalesce(Category.role, "").in_(SAVINGS_ROLES)


def not_savings_category() -> ColumnElement[bool]:
    """Tout le reste, y compris les catégories sans rôle et les lignes sans catégorie (jointure externe)."""
    return func.coalesce(Category.role, "").notin_(SAVINGS_ROLES)


def interest_criterion() -> ColumnElement[bool]:
    """Intérêts reçus : type `Interets`, ou entrée d'une catégorie de rôle `interets` (requête jointe à `Category`).

    Une sortie de cette catégorie (agios) est une dépense, jamais des intérêts perçus."""
    return or_(
        Transaction.type == "Interets",
        and_(Transaction.type == "Entree", func.coalesce(Category.role, "") == "interets"),
    )


def income_criterion(db: Session) -> ColumnElement[bool]:
    """Ce qui compte comme revenu en vue globale (la requête doit être jointe à `Account`).

    - une entrée sur un compte courant ;
    - une entrée sur un autre compte (livret…) seulement si sa catégorie est de type « revenu »
      (marquage explicite) : un dépôt non lié n'est pas un revenu ;
    - les intérêts (type `Interets`), de nature explicite.
    `Solde Initial` n'en fait jamais partie. Les virements internes sont exclus à part (`is_transfer`).
    """
    revenue_categories = db.query(Category.id).filter(Category.type == "revenu")
    return or_(
        Transaction.type == "Interets",
        and_(
            Transaction.type == "Entree",
            or_(Account.type == "courant", Transaction.category_id.in_(revenue_categories)),
        ),
    )


def budget_versement_ids(db: Session) -> Query[Any]:
    """Versements alimentés par un compte du budget (virement interne lié).

    Seuls ceux-là sont de l'argent « investi » au sens du budget : un versement
    sans virement lié (rapatriement d'un ancien contrat, solde initial,
    intéressement versé directement) n'a pas été prélevé sur les revenus du mois,
    et un couple non lié est déjà compté par la sortie catégorisée.
    """
    return db.query(Transaction.linked_investment_transaction_id).filter(
        Transaction.is_transfer == True,
        Transaction.linked_investment_transaction_id.isnot(None),
    )


def opening_overdraft() -> ColumnElement[bool]:
    """Découvert de départ d'un compte relié à une banque : une sortie « Solde Initial », enregistrée comme virement sans contrepartie."""
    return and_(
        Transaction.type == "Sortie", func.coalesce(Transaction.original_merchant, "") == "Solde Initial",  # jamais NULL : se nie
        Transaction.is_transfer.is_(True), Transaction.linked_transaction_id.is_(None),
    )


def opening_balances_eur(db: Session, start: datetime, end: datetime, rates: dict[str, float]) -> float:
    """Soldes initiaux saisis dans [start, end) sur les comptes actifs à soi, en EUR.

    Ouvrir (ou commencer à suivre) un compte fait apparaître son solde dans le patrimoine
    sans que ce soit un gain : on le retranche des variations de patrimoine. Le découvert de départ d'un compte
    relié à une banque (sortie « Solde Initial », `services/comptes/banking/sync.py`) y compte en négatif.
    """
    overdraft = opening_overdraft()
    amount = case((overdraft, -Transaction.amount), else_=Transaction.amount)
    rows = (
        db.query(Account.currency, func.coalesce(func.sum(amount), 0.0))
        .join(Account, Transaction.account_id == Account.id)
        .filter(
            or_(Transaction.type == "Solde Initial", overdraft),
            Transaction.date >= start,
            Transaction.date < end,
            Account.active.is_(True),
            own_account(),
        )
        .group_by(Account.currency)
        .all()
    )
    return float(sum_eur(rows, rates))


def savings_account_ids(db: Session) -> list[int]:
    """Comptes d'épargne actifs à soi (vue globale)."""
    return [acc_id for (acc_id,) in db.query(Account.id).filter(Account.type == "epargne", Account.active.is_(True), own_account())]


def savings_events_by_account(db: Session, account_ids: list[int], end_date: datetime) -> dict[int, list[tuple[datetime, int, float]]]:
    events: dict[int, list[tuple[datetime, int, float]]] = {acc_id: [] for acc_id in account_ids}
    if not account_ids:
        return events

    snapshots = (
        db.query(BalanceSnapshot)
        .filter(BalanceSnapshot.account_id.in_(account_ids), BalanceSnapshot.date < end_date)
        .order_by(BalanceSnapshot.date.asc(), BalanceSnapshot.id.asc())
        .all()
    )
    for snap in snapshots:
        events[snap.account_id].append((snap.date, 1, float(snap.current_value)))

    transactions = (
        db.query(Transaction)
        .filter(Transaction.account_id.in_(account_ids), Transaction.date < end_date)
        .order_by(Transaction.date.asc(), Transaction.id.asc())
        .all()
    )
    for tx in transactions:
        events[tx.account_id].append((tx.date, 0, float(tx.running_balance)))

    for acc_id, items in events.items():
        items.sort(key=lambda item: (item[0], item[1]))
        events[acc_id] = items
    return events


def ticket_restaurant_account_ids(db: Session) -> set[int]:
    """Comptes tickets restaurant, exclus du budget. Le compte du salaire n'en est jamais un, quel que soit son nom."""
    from app.models.salary_config import SalaryConfig
    ticket_account_ids = set()
    try:
        salary_config = db.query(SalaryConfig).filter(SalaryConfig.is_active == True).first()
        if salary_config and salary_config.ticket_account_id:
            ticket_account_ids.add(salary_config.ticket_account_id)

        matching_accounts = db.query(Account.id).filter(
            (Account.name.ilike("%ticket%restaurant%")) |
            (Account.name.ilike("%tickets%restaurant%")) |
            (Account.type == "ticket_restaurant")
        ).all()
        for acc_id_tuple in matching_accounts:
            ticket_account_ids.add(acc_id_tuple[0])
        if salary_config:
            ticket_account_ids.discard(salary_config.salary_account_id)
    except SQLAlchemyError as e:
        logger.warning(f"Error getting ticket restaurant accounts: {e}")

    return ticket_account_ids


def active_recurrings(db: Session, account_id: int | None, tr_accounts: set[int]) -> list[RecurringTransaction]:
    """Récurrences actives ; pour un compte, y compris les virements récurrents qui arrivent dessus."""
    query = db.query(RecurringTransaction).filter(RecurringTransaction.is_active.is_(True))
    if account_id:
        query = query.filter(or_(RecurringTransaction.account_id == account_id,
                                 RecurringTransaction.transfer_to_account_id == account_id))
    else:
        query = query.join(Account, RecurringTransaction.account_id == Account.id).filter(
            own_account(), Account.active.is_(True), RecurringTransaction.account_id.notin_(tr_accounts))
    return query.all()
