"""Instance de démonstration : placements (PEA en ETF et actions, assurance-vie valorisée par relevés)."""

from __future__ import annotations

import json
from datetime import date, timedelta
from typing import TYPE_CHECKING, Any

from sqlalchemy.orm import Session

from app.integrations.etf_providers.demo_snapshot import DemoSnapshot
from app.models.account import Account
from app.models.balance_snapshot import BalanceSnapshot
from app.models.etf_profile import EtfProfile
from app.models.investment_transaction import InvestmentTransaction
from app.models.security_price import SecurityPrice
from app.repositories.investissement import etf_profiles as etf_profiles_repo
from app.services.budget.transfers import link_pair
from app.services.investissement import etf_composition
from app.services.systeme.demo.data import DEMO_ETFS, SECURITIES, TO_AV, TO_PEA, TRANSFER_DAY, _price_on

if TYPE_CHECKING:
    from app.services.systeme.demo.generator import DemoBuilder


def _etf_profiles(db: Session) -> dict[str, int]:
    created = {
        ticker: EtfProfile(name=SECURITIES[ticker][0], ticker=ticker, isin=SECURITIES[ticker][1],
                           aliases=json.dumps([ticker, SECURITIES[ticker][1]]))
        for ticker in DEMO_ETFS
    }
    db.add_all(created.values())
    db.flush()
    return {ticker: profile.id for ticker, profile in created.items()}

async def load_etf_compositions(db: Session) -> None:
    """Compositions figées (la démo bloque l'actualisation) : synthétiques décomposés par l'ETF de leur indice."""
    for profile in etf_profiles_repo.get_many(db, set(etf_profiles_repo.ids_by_isin(db, {SECURITIES[t][1] for t in DEMO_ETFS}).values())):
        await etf_composition.refresh(db, profile, providers=[DemoSnapshot()])


def build_pea(b: DemoBuilder, pea: Account, courant: Account, prices: dict[str, dict[date, float]]) -> None:
    """PEA : versements mensuels liés au courant, achats d'ETF, dividendes."""
    profiles = _etf_profiles(b.db)
    cash = 0.0

    def add(day: date, tx_type: str, amount: float, **extra: Any) -> InvestmentTransaction:
        nonlocal cash
        amount = round(amount, 2)
        cash += amount if tx_type in ("versement", "dividende") else -amount
        inv = InvestmentTransaction(account_id=pea.id, date=b.when(day, 10), type=tx_type, amount=amount,
                                    currency="EUR", original_amount=amount, **extra)
        b.db.add(inv)
        return inv

    def buy(day: date, ticker: str, quantity: int) -> None:
        name, isin, *_ = SECURITIES[ticker]
        price = _price_on(prices[ticker], day)
        fees = 1.0
        add(day, "achat", quantity * price + fees, ticker=ticker, isin=isin, quantity=quantity, unit_price=price,
            price_currency="EUR", fees=fees, note=name, etf_profile_id=profiles.get(ticker))

    first = b.start
    add(first, "versement", 6000.0, note="Versement initial")
    buy(first, "CW8.PA", 9)
    buy(first, "TTE.PA", 25)

    for month in b.months():
        day = b.day_in(month, TRANSFER_DAY)
        if day is None:
            continue
        out = b.tx(courant, day, "Sortie", "Virement PEA", TO_PEA, hour=9)
        inv = add(day, "versement", TO_PEA, note="Versement mensuel")
        b.db.flush()
        link_pair(b.db, out, inv, "investment", "manual")
        buy_day = day + timedelta(days=1)
        if buy_day > b.today:
            continue
        world = int(cash * 0.8 // _price_on(prices["CW8.PA"], buy_day))
        if world:
            buy(buy_day, "CW8.PA", world)
        emerging = int((cash - 1) // _price_on(prices["PAEEM.PA"], buy_day))
        if month.month % 3 == 0 and emerging:
            buy(buy_day, "PAEEM.PA", emerging)
        if month.month in (1, 4, 6, 10) and (div_day := b.day_in(month, 20)):
            add(div_day, "dividende", 25 * 0.79, ticker="TTE.PA", isin=SECURITIES["TTE.PA"][1],
                note="Dividende TotalEnergies")
    b.db.flush()

def build_life_insurance(b: DemoBuilder, av: Account) -> None:
    """Valorisée par relevés mensuels (fonds euros + unités de compte)."""
    b.tx(av, b.start, "Solde Initial", "Solde initial", 8000.0, hour=0)
    value = 8000.0
    b.db.add(BalanceSnapshot(account_id=av.id, date=b.when(b.start, 0), current_value=value,
                                note="Point zéro", is_zero_point=True))
    for month in b.months():
        if b.day_in(month, TRANSFER_DAY) is None:
            break
        value = value * (1 + b.rng.gauss(0.004, 0.012)) + TO_AV
        next_month = date(month.year + month.month // 12, month.month % 12 + 1, 1)
        snap_day = min(next_month - timedelta(days=1), b.today)
        b.db.add(BalanceSnapshot(account_id=av.id, date=b.when(snap_day, 20), current_value=round(value, 2),
                                    note="Relevé mensuel"))
    b.db.flush()

def store_prices(db: Session, prices: dict[str, dict[date, float]]) -> None:
    db.add_all(
        SecurityPrice(ticker=ticker, date=day, close=close, currency="EUR", source="demo")
        for ticker, points in prices.items()
        for day, close in points.items()
    )
