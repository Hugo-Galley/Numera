"""Requêtes des récurrences attendues sur un compte relié à une banque (`services/budget/expected.py`)."""
from collections.abc import Collection
from datetime import datetime

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.recurring_decision import RecurringDecision
from app.models.recurring_transaction import RecurringTransaction
from app.models.salary_config import SalaryConfig
from app.models.salary_month import SalaryMonth
from app.models.transaction import Transaction

CASH_TYPES = ("Entree", "Sortie", "Interets")


def tracked_rules(db: Session, account_ids: Collection[int]) -> list[RecurringTransaction]:
    """Récurrences actives en espèces de ces comptes, hors tickets restaurant et achats de titres sans virement
    (la banque ne dit rien des parts achetées : ils restent générés)."""
    tickets = db.query(SalaryConfig.ticket_recurring_id).filter(SalaryConfig.ticket_recurring_id.isnot(None))
    return db.query(RecurringTransaction).filter(
        RecurringTransaction.account_id.in_(account_ids),
        RecurringTransaction.is_active.is_(True),
        RecurringTransaction.type.in_(CASH_TYPES),
        RecurringTransaction.id.notin_(tickets),
        or_(RecurringTransaction.ticker.is_(None), RecurringTransaction.ticker == "",
            RecurringTransaction.transfer_to_account_id.isnot(None)),
    ).order_by(RecurringTransaction.id).all()


def confirmed_rules(db: Session) -> list[RecurringTransaction]:
    """Dépenses récurrentes actives, jamais générées, dont un libellé bancaire a été confirmé."""
    confirmed = db.query(RecurringDecision.recurring_transaction_id).filter(RecurringDecision.accepted.is_(True))
    return db.query(RecurringTransaction).filter(
        RecurringTransaction.is_active.is_(True), RecurringTransaction.auto_generate.is_(False),
        RecurringTransaction.type == "Sortie", RecurringTransaction.transfer_to_account_id.is_(None),
        RecurringTransaction.id.in_(confirmed),
    ).order_by(RecurringTransaction.id).all()


def realized(db: Session, rule_ids: Collection[int], since: datetime) -> list[Transaction]:
    """Opérations déjà rattachées à ces récurrences."""
    return db.query(Transaction).filter(
        Transaction.recurring_transaction_id.in_(rule_ids), Transaction.date >= since,
    ).order_by(Transaction.date, Transaction.id).all()


def free_operations(db: Session, account_ids: Collection[int], since: datetime, until: datetime) -> list[Transaction]:
    """Opérations de ces comptes rattachées à aucune récurrence, dans [since, until[."""
    return db.query(Transaction).filter(
        Transaction.account_id.in_(account_ids), Transaction.date >= since, Transaction.date < until,
        Transaction.type.in_(CASH_TYPES), Transaction.recurring_transaction_id.is_(None),
        Transaction.is_provisional.is_(False),
    ).order_by(Transaction.date, Transaction.id).all()


def decisions(db: Session, rule_ids: Collection[int]) -> list[RecurringDecision]:
    return db.query(RecurringDecision).filter(RecurringDecision.recurring_transaction_id.in_(rule_ids)).all()


def salary_configs(db: Session) -> dict[int, SalaryConfig]:
    """Configuration salaire active par récurrence de salaire."""
    rows = db.query(SalaryConfig).filter(SalaryConfig.is_active.is_(True), SalaryConfig.salary_recurring_id.isnot(None))
    return {config.salary_recurring_id: config for config in rows if config.salary_recurring_id is not None}


def salary_months(db: Session, config_ids: Collection[int]) -> dict[tuple[int, str], SalaryMonth]:
    rows = db.query(SalaryMonth).filter(SalaryMonth.salary_config_id.in_(config_ids)).all()
    return {(month.salary_config_id, month.month_label): month for month in rows}


def transfers_to_link(db: Session, rule_ids: Collection[int], since: datetime) -> list[Transaction]:
    """Sorties rattachées à un virement récurrent, sans contrepartie."""
    return db.query(Transaction).filter(
        Transaction.recurring_transaction_id.in_(rule_ids), Transaction.type == "Sortie", Transaction.date >= since,
        Transaction.is_transfer.is_(False), Transaction.is_transfer_ignored.is_(False),
    ).all()


def free_credits(db: Session, account_id: int, amount: float, since: datetime, until: datetime) -> list[Transaction]:
    return db.query(Transaction).filter(
        Transaction.account_id == account_id, Transaction.type == "Entree", Transaction.is_transfer.is_(False),
        Transaction.is_transfer_ignored.is_(False), Transaction.date >= since, Transaction.date < until,
        Transaction.amount.between(amount - 0.005, amount + 0.005),
    ).all()


def add(db: Session, decision: RecurringDecision) -> None:
    db.add(decision)


def delete(db: Session, decision: RecurringDecision) -> None:
    db.delete(decision)
