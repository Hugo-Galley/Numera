"""Préparation des échéances récurrentes : tout ce qui demande le réseau (cours, taux), avant d'écrire.

`services/budget/recurring.py` écrit ensuite ces échéances d'un bloc, verrou d'écriture pris : aucun appel réseau
n'est fait pendant qu'il est tenu.
"""
import math
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

import httpx
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.core.time import today_local
from app.domain.recurring import investment_leg_type
from app.integrations import yahoo_finance
from app.integrations.currency import CurrencyConversionError
from app.models.account import Account
from app.models.recurring_transaction import RecurringTransaction
from app.repositories.budget import recurring as repo
from app.services.comptes.exchange_rates import convert_amount, get_historical_rate
from app.services.investissement.market import quotes as market_quotes

logger = get_logger(__name__)


@dataclass(frozen=True)
class SecurityLeg:
    """Opération d'investissement d'une échéance : type et taille de l'achat (`_size_trade`)."""
    type: str
    quantity: float | None
    unit_price: float | None
    price_currency: str | None
    invested: float | None


@dataclass(frozen=True)
class PlannedOccurrence:
    """Échéance prête à écrire : montant dans la devise du compte, opération titres ou contrepartie de virement."""
    when: datetime
    amount: float
    security: SecurityLeg | None = None
    credit: tuple[float | None, dict[str, Any] | None] | None = None


async def _market_price(db: Session, ticker: str, day: date) -> tuple[float, str | None] | None:
    """Cours d'un titre pour l'échéance `day` : clôture historique du jour (échéance passée, y compris
    rattrapée après coup), sinon cotation en direct. None si aucun cours exploitable."""
    try:
        if day < today_local():
            hist = await market_quotes.get_price_on(db, ticker, day)
            market_quotes.persist_fetched_prices(db)  # ne pas garder le verrou pendant la cotation qui peut suivre
            if hist and hist["price"] and float(hist["price"]) > 0:
                return round(float(hist["price"]), 4), hist.get("currency")
        quotes = await market_quotes.get_market_quotes([ticker], db=db)
        q_data = quotes.get(ticker, {})
        if q_data.get("price") and float(q_data["price"]) > 0:
            return round(float(q_data["price"]), 4), q_data.get("currency")
    except (httpx.HTTPError, yahoo_finance.YahooUnavailable, SQLAlchemyError, ValueError, TypeError, KeyError) as e:
        logger.warning(f"Could not fetch a price for recurring buy of {ticker} on {day}: {e}")
    finally:
        market_quotes.persist_fetched_prices(db)  # ne pas garder le verrou pendant l'appel réseau suivant
    return None


async def _store_rates(db: Session, day: date, currencies: set[str]) -> None:
    """Met en base les taux du jour, un appel réseau à la fois, sans garder le verrou d'écriture entre deux appels."""
    for currency in sorted(currencies - {"EUR"}):
        await get_historical_rate(db, day, currency)
        db.commit()


async def _convert(db: Session, amount: float, from_currency: str, to_currency: str, day: date) -> float:
    if from_currency == to_currency:
        return amount
    await _store_rates(db, day, {from_currency, to_currency})
    return await convert_amount(amount, from_currency, to_currency, date=day, db=db)


async def _size_trade(
    db: Session, rd: RecurringTransaction, account_currency: str, amount: float, currency: str, occ: datetime
) -> tuple[float | None, float | None, str | None, float | None]:
    """Quantité, prix unitaire, devise du prix et montant réellement investi d'un achat récurrent de `amount`.

    Quantité et prix fixés dans la règle : repris tels quels. Sinon le prix vient du cours de clôture
    à la date de l'échéance (devise de cotation) et la quantité = montant ÷ prix. Avec `whole_shares`,
    la quantité est arrondie à l'entier inférieur : le montant investi (4e valeur, devise du compte)
    devient parts × cours, le reliquat reste en espèces chez le courtier (si le montant ne couvre pas une
    part entière, la quantité reste fractionnaire). Ce montant vaut None quand
    la règle n'impose pas de parts entières (ou si la taille de l'achat est inconnue).
    """
    unit_price = rd.unit_price
    quantity = rd.quantity
    price_currency = currency if unit_price else None  # prix fixé dans la règle : devise de la règle
    invested: float | None = None

    if rd.ticker and (not quantity or quantity <= 0 or not unit_price):
        market = await _market_price(db, rd.ticker.upper().strip(), occ.date())
        if market:
            unit_price, quoted_currency = market
            price_currency = quoted_currency or account_currency

    if (not quantity or quantity <= 0) and unit_price and unit_price > 0:
        try:
            price_in_account = await _convert(db, unit_price, price_currency or account_currency, account_currency, occ.date())
            whole = math.floor(amount / price_in_account + 1e-9)
            if rd.whole_shares and whole >= 1:
                quantity = float(whole)
                invested = round(quantity * price_in_account, 2)
            else:
                # Montant inférieur au prix d'une part : on garde la quantité fractionnaire plutôt qu'un achat nul
                quantity = round(amount / price_in_account, 6)
        except CurrencyConversionError as exc:
            logger.warning(f"Recurring tx {rd.id}: cannot size the trade ({exc})")
    elif quantity and (not unit_price or unit_price <= 0) and amount > 0:
        unit_price = round(amount / quantity, 4)
        price_currency = account_currency
    return quantity, unit_price, price_currency, invested


async def _prepare_cost_rates(db: Session, day: date, currencies: set[str | None]) -> None:
    """Taux que la reconstruction des positions lira verrou tenu (coût en euros). Sans taux, elle garde un coût inconnu."""
    try:
        await _store_rates(db, day, {c for c in currencies if c})
    except CurrencyConversionError as exc:
        logger.warning(f"No rate for the cost of a recurring buy on {day}: {exc}")


async def transfer_credit(
    db: Session, rd: RecurringTransaction, account: Account, dest: Account, amount: float, currency: str, when: datetime
) -> tuple[float | None, dict[str, Any] | None]:
    """Montant (devise de `dest`, None si identique) et achat de titres de la jambe créditrice d'un
    virement récurrent arrivant le `when`. Lève CurrencyConversionError sans taux disponible."""
    transfer_amount = None
    if dest.currency != account.currency:
        transfer_amount = await _convert(db, amount, account.currency, dest.currency, when.date())

    trade = None
    if rd.ticker and dest.type == "investissement":
        leg_amount = transfer_amount if transfer_amount is not None else amount
        qty, price, price_cur, invested = await _size_trade(db, rd, dest.currency, leg_amount, currency, when)
        if invested is not None:
            transfer_amount = invested  # parts entières : seul le coût des parts arrive en versement
        trade = {
            "ticker": rd.ticker.upper().strip(),
            "isin": rd.isin.upper().strip() if rd.isin else None,
            "quantity": qty,
            "unit_price": price,
            "price_currency": price_cur,
            "asset_class": rd.asset_class,
            "sector": rd.sector,
            "geographic_zone": rd.geographic_zone,
            "etf_profile_id": rd.etf_profile_id,
        }
        await _prepare_cost_rates(db, when.date(), {dest.currency, price_cur})
    return transfer_amount, trade


async def plan_occurrence(db: Session, rd: RecurringTransaction, account: Account, occ: datetime) -> PlannedOccurrence | None:
    """Échéance prête à écrire. None sans taux de change : on s'arrête là pour réessayer plus tard."""
    try:
        amount = await _convert(db, rd.amount, rd.currency, account.currency, occ.date())
        is_inv, inv_type = investment_leg_type(rd.type, account.type, bool(rd.ticker), bool(rd.transfer_to_account_id))
        if is_inv and inv_type in ("versement", "retrait", "dividende"):
            security = SecurityLeg(inv_type, *await _size_trade(db, rd, account.currency, amount, rd.currency, occ))
            if rd.ticker:
                await _prepare_cost_rates(db, occ.date(), {account.currency, rd.currency, security.price_currency})
            return PlannedOccurrence(occ, amount, security=security)
        dest = repo.get_account(db, rd.transfer_to_account_id) if rd.transfer_to_account_id else None
        credit = None
        if dest and not rd.transfer_credit_day:
            credit = await transfer_credit(db, rd, account, dest, amount, rd.currency, occ)
        return PlannedOccurrence(occ, amount, credit=credit)
    except CurrencyConversionError as exc:
        logger.warning(f"Skipping recurring tx {rd.id} at {occ.date()}: {exc}")
        return None
