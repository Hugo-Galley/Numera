from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.models.account import Account
from app.models.etf_profile import EtfProfile
from app.models.investment_transaction import InvestmentTransaction
from app.models.portfolio_holding import PortfolioHolding
from app.models.recurring_transaction import RecurringTransaction
from app.models.salary_config import SalaryConfig
from app.models.transaction import Transaction


def generatable_rules(db: Session) -> list[RecurringTransaction]:
    """Règles actives à génération automatique, hors récurrences gérées par la configuration salaire."""
    salary_managed_ids: set[int] = set()
    for sc in db.query(SalaryConfig).filter(SalaryConfig.is_active == True).all():
        salary_managed_ids.update(i for i in (sc.salary_recurring_id, sc.ticket_recurring_id) if i)
    rules = db.query(RecurringTransaction).filter(
        RecurringTransaction.is_active == True,
        RecurringTransaction.auto_generate == True,
    ).all()
    return [rd for rd in rules if rd.id not in salary_managed_ids]


def auto_generated_rules(db: Session, account_id: int) -> list[RecurringTransaction]:
    return db.query(RecurringTransaction).filter(
        RecurringTransaction.account_id == account_id, RecurringTransaction.auto_generate.is_(True)).all()


def get_account(db: Session, account_id: int) -> Account | None:
    return db.query(Account).filter(Account.id == account_id).first()


def get_rule(db: Session, rule_id: int) -> RecurringTransaction | None:
    return db.query(RecurringTransaction).filter(RecurringTransaction.id == rule_id).first()


def rule_values(rule: RecurringTransaction) -> dict[str, Any]:
    """Valeurs de toutes les colonnes de la règle."""
    return {column.key: getattr(rule, column.key) for column in RecurringTransaction.__mapper__.column_attrs}


def lock_rule(db: Session, rule_id: int) -> bool:
    """Prend le verrou d'écriture sur la règle (mise à jour neutre), rendu au commit. False si elle n'existe plus."""
    return db.query(RecurringTransaction).filter(RecurringTransaction.id == rule_id).update(
        {RecurringTransaction.is_active: RecurringTransaction.is_active}, synchronize_session=False) == 1


def lock_transfer_due(db: Session, sortie_id: int) -> bool:
    """Prend le verrou d'écriture sur une sortie en transit, rendu au commit. False si son crédit n'est plus à créer
    (déjà crédité, relié ou délié entre-temps)."""
    return db.query(Transaction).filter(
        Transaction.id == sortie_id,
        Transaction.transfer_credit_due.isnot(None),
        Transaction.is_transfer.is_(False),
        Transaction.is_transfer_ignored.is_(False),
        Transaction.linked_transaction_id.is_(None),
        Transaction.linked_investment_transaction_id.is_(None),
    ).update({Transaction.transfer_credit_due: Transaction.transfer_credit_due}, synchronize_session=False) == 1


def yearly_rules(db: Session, account_id: int) -> list[RecurringTransaction]:
    return db.query(RecurringTransaction).filter(
        RecurringTransaction.account_id == account_id, RecurringTransaction.frequency == "yearly").all()


def list_page(db: Session, skip: int, limit: int) -> list[RecurringTransaction]:
    return db.query(RecurringTransaction).offset(skip).limit(limit).all()


def security_name_sources(
    db: Session, tickers: set[str], profile_ids: set[int]
) -> tuple[dict[int, str], dict[str, str], dict[str, str]]:
    """Noms lisibles des titres, en 3 requêtes groupées : profils ETF par id, profils ETF par ticker,
    positions par ticker (`asset_name`)."""
    by_id: dict[int, str] = {}
    profile_by_ticker: dict[str, str] = {}
    holding_by_ticker: dict[str, str] = {}
    if profile_ids:
        by_id = dict(db.query(EtfProfile.id, EtfProfile.name).filter(EtfProfile.id.in_(profile_ids)).all())
    if tickers:
        profile_by_ticker = dict(db.query(EtfProfile.ticker, EtfProfile.name).filter(EtfProfile.ticker.in_(tickers)).all())
        holding_by_ticker = dict(
            db.query(PortfolioHolding.ticker, PortfolioHolding.asset_name).filter(PortfolioHolding.ticker.in_(tickers)).all()
        )
    return by_id, profile_by_ticker, holding_by_ticker


def transfers_due(db: Session, now: datetime) -> list[Transaction]:
    """Sorties de virements récurrents à arrivée différée dont la date d'arrivée est passée."""
    return db.query(Transaction).filter(
        Transaction.transfer_credit_due.isnot(None), Transaction.transfer_credit_due <= now
    ).order_by(Transaction.transfer_credit_due).all()


def detach_rule(db: Session, rule_id: int) -> None:
    """Délie de la règle les opérations générées et la configuration salaire, avant suppression."""
    for column in (Transaction.recurring_transaction_id, InvestmentTransaction.recurring_transaction_id,
                   SalaryConfig.salary_recurring_id, SalaryConfig.ticket_recurring_id):
        db.query(column.class_).filter(column == rule_id).update({column: None}, synchronize_session=False)


def add(db: Session, obj: RecurringTransaction) -> None:
    db.add(obj)
    db.flush()


def delete(db: Session, rule: RecurringTransaction) -> None:
    db.delete(rule)


def rules_by_ids(db: Session, rule_ids: set[int]) -> dict[int, RecurringTransaction]:
    """Règles par id, en une requête."""
    if not rule_ids:
        return {}
    return {rd.id: rd for rd in db.query(RecurringTransaction).filter(RecurringTransaction.id.in_(rule_ids))}


def accounts_by_ids(db: Session, account_ids: set[int]) -> dict[int, Account]:
    """Comptes par id, en une requête."""
    if not account_ids:
        return {}
    return {acc.id: acc for acc in db.query(Account).filter(Account.id.in_(account_ids))}
