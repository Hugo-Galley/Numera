"""Revenus et coûts d'un compte titres : plus-values réalisées, dividendes et frais, en EUR."""
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session

from app.core.time import end_of_today
from app.domain.dividends import own_dividends, owned_shares
from app.domain.holdings import Replay, is_trade
from app.models.portfolio_holding import PortfolioHolding
from app.repositories.investissement import investment_transactions as tx_repo
from app.services.investissement.dividends import load_dividends_eur
from app.services.investissement.portfolio.books import FxBook


def realized_summary(replay: Replay) -> tuple[dict[int, dict[str, Any]], float, int]:
    """Plus-values réalisées par année, total et nombre de ventes au coût inconnu."""
    realized_by_year: dict[int, dict[str, Any]] = {}
    realized_total = 0.0
    realized_unknown = 0
    for sale in replay.realized:
        entry = realized_by_year.setdefault(sale.date.year, {"year": sale.date.year, "realized_eur": 0.0, "proceeds_eur": 0.0, "sales": 0})
        entry["sales"] += 1
        if sale.realized_eur is None:
            realized_unknown += 1
            continue
        entry["realized_eur"] += sale.realized_eur
        entry["proceeds_eur"] += sale.proceeds_eur or 0.0
        realized_total += sale.realized_eur
    return realized_by_year, realized_total, realized_unknown


@dataclass(frozen=True)
class DividendIncome:
    """Dividendes nets et retenues du compte entier, et la part nette qui est à soi (positions partagées avec un tiers)."""

    net: float
    last_12m: float
    withholding: float
    own_net: float
    own_last_12m: float


async def dividend_totals(db: Session, account_id: int, today: datetime, holdings: Iterable[PortfolioHolding]) -> DividendIncome:
    """Dividendes reçus à ce jour, au total et sur les 12 derniers mois."""
    rows = await load_dividends_eur(db, account_id)
    own = own_dividends(rows, owned_shares(holdings))
    since = today - timedelta(days=365)
    return DividendIncome(
        net=sum(r.net_eur for r in rows),
        last_12m=sum(r.net_eur for r in rows if r.tx.date >= since),
        withholding=sum(r.tax_eur for r in rows),
        own_net=sum(r.net_eur for r in own),
        own_last_12m=sum(r.net_eur for r in own if r.tx.date >= since),
    )


async def fees_eur(db: Session, account_id: int, baseline_date: datetime | None, currency: str, fx: FxBook) -> float:
    """Frais à ce jour, postérieurs au Point Zéro : opérations `frais` et frais de courtage des achats/ventes."""
    total = 0.0
    for tx in tx_repo.for_account(db, account_id, before=end_of_today()):
        if baseline_date is not None and tx.date <= baseline_date:
            continue
        if tx.type == "frais":
            converted = await fx.convert(tx.amount, currency, "EUR", tx.date.date())
        elif tx.fees and tx.type in ("achat", "vente", "versement", "retrait") and is_trade(tx.type, tx.ticker, tx.quantity):
            converted = await fx.convert(tx.fees, (tx.price_currency or tx.currency or "EUR").upper(), "EUR", tx.date.date())
        else:
            continue
        total += converted or 0.0
    return total
