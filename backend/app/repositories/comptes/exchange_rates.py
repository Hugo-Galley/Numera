"""Taux de change historiques mis en cache (`historical_exchange_rates`)."""
from datetime import date as date_type

from sqlalchemy import func
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.orm import Session

from app.models.account import Account
from app.models.exchange_rate import HistoricalExchangeRate
from app.models.investment_transaction import InvestmentTransaction
from app.models.transaction import Transaction
from app.repositories.comptes.balances import own_account


def find_rate(db: Session, day: date_type, currency: str) -> float | None:
    row = (
        db.query(HistoricalExchangeRate.rate)
        .filter(HistoricalExchangeRate.date == day, HistoricalExchangeRate.currency == currency)
        .first()
    )
    return row[0] if row else None


def store_rate(db: Session, day: date_type, currency: str, rate: float) -> None:
    """Enregistre un taux sans erreur si un autre appel l'a déjà fait. Ne commit pas."""
    db.execute(
        insert(HistoricalExchangeRate)
        .values(date=day, currency=currency, rate=rate)
        .on_conflict_do_nothing(index_elements=["date", "currency"])
    )


def rates_between(db: Session, currency: str, start: date_type, end: date_type) -> dict[date_type, float]:
    """Taux (1 EUR = X `currency`) stockés de `start` inclus à `end` exclu, en une requête."""
    rows = (
        db.query(HistoricalExchangeRate.date, HistoricalExchangeRate.rate)
        .filter(HistoricalExchangeRate.currency == currency,
                HistoricalExchangeRate.date >= start, HistoricalExchangeRate.date < end)
        .all()
    )
    return dict(rows)


def account_currency(db: Session, account_id: int) -> str:
    return db.query(Account.currency).filter(Account.id == account_id).scalar() or "EUR"


def foreign_currencies(db: Session) -> list[str]:
    """Devises de mes comptes, hors euro."""
    rows = db.query(Account.currency).filter(own_account(), Account.currency != "EUR").distinct()
    return sorted({currency.upper() for (currency,) in rows if currency} - {"EUR"})


def first_flow_day(db: Session) -> date_type | None:
    """Jour de la première transaction ou opération de placement."""
    firsts = [db.query(func.min(model.date)).scalar() for model in (Transaction, InvestmentTransaction)]
    days = [first.date() for first in firsts if first is not None]
    return min(days) if days else None


def store_rates(db: Session, currency: str, rates: dict[date_type, float]) -> None:
    """Enregistre une série de taux en une instruction groupée, sans erreur sur un jour déjà présent. Ne commit pas."""
    if not rates:
        return
    db.execute(
        insert(HistoricalExchangeRate).on_conflict_do_nothing(index_elements=["date", "currency"]),
        [{"date": day, "currency": currency, "rate": rate} for day, rate in rates.items()],
    )
