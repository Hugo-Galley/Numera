"""Positions enrichies pour l'affichage : cours, valeur, plus-value, dividendes reçus et rendement total."""
from typing import Any

from sqlalchemy.orm import Session

from app.domain.currency import eur_or_none
from app.domain.dividends import HoldingDividends, summarize_by_holding
from app.domain.holdings import holding_profile, holding_returns, is_etf_holding, isin_missing, weights_pct
from app.integrations.currency import get_exchange_rates
from app.models.etf_profile import EtfProfile
from app.models.portfolio_holding import PortfolioHolding
from app.repositories.investissement import etf_profiles as etf_repo
from app.schemas.holding import PortfolioHoldingRead
from app.services.investissement.dividends import load_dividends_eur
from app.services.investissement.market.quotes import get_market_quotes, persist_fetched_prices


def enrich_holding(holding: PortfolioHolding, quotes: dict[str, Any], rates: dict[str, Any], divs: HoldingDividends | None = None,
                   profiles: list[EtfProfile] | None = None) -> PortfolioHoldingRead:
    sym = holding.ticker.upper().strip()
    quote = quotes.get(sym, {})
    price = quote.get("price", 0.0) or 0.0
    price_eur = quote.get("price_eur", 0.0) or 0.0
    divs = divs or HoldingDividends()
    pru_eur = eur_or_none(holding.buy_price_avg, holding.currency, rates) if holding.buy_price_avg else None
    figures = holding_returns(holding.quantity, price_eur, holding.cost_basis_eur, pru_eur, divs.total_eur)
    value_eur, invested_eur = figures["value_eur"], figures["invested_eur"]

    return PortfolioHoldingRead(
        id=holding.id,
        account_id=holding.account_id,
        ticker=holding.ticker,
        isin=holding.isin,
        asset_name=holding.asset_name,
        quantity=holding.quantity,
        buy_price_avg=holding.buy_price_avg,
        currency=holding.currency,
        cost_basis_eur=holding.cost_basis_eur,
        etf_profile_id=holding.etf_profile_id,
        held_for=holding.held_for,
        held_for_quantity=holding.held_for_quantity,
        created_at=holding.created_at,
        updated_at=holding.updated_at,
        current_price=round(price, 4) if price > 0 else None,
        current_price_eur=round(price_eur, 4) if price_eur > 0 else None,
        quote_currency=quote.get("currency") if price > 0 else None,
        price_date=quote.get("price_date") if price > 0 else None,
        price_stale=bool(quote.get("stale", price <= 0)),
        current_value_eur=round(value_eur, 2) if value_eur > 0 else None,
        total_invested_eur=round(invested_eur, 2) if invested_eur is not None else None,
        gain_eur=figures["gain_eur"],
        gain_pct=figures["gain_pct"],
        is_etf=is_etf_holding(quote.get("type"), holding.ticker, holding.isin,
                           holding_profile(profiles or [], holding.etf_profile_id, holding.ticker, holding.isin)),
        isin_missing=isin_missing(holding.isin, quote.get("type"), holding.ticker),
        pays_dividends=holding.pays_dividends,
        dividends_received_eur=round(divs.total_eur, 2),
        dividends_12m_eur=round(divs.last_12m_eur, 2),
        last_dividend_date=divs.last_date.isoformat() if divs.last_date else None,
        total_return_eur=figures["total_return_eur"],
        total_return_pct=figures["total_return_pct"],
    )


async def enrich_all(db: Session, holdings: list[PortfolioHolding]) -> list[PortfolioHoldingRead]:
    quotes = await get_market_quotes([h.ticker for h in holdings], db=db)
    persist_fetched_prices(db)
    rates = await get_exchange_rates("EUR")
    dividends = summarize_by_holding(await load_dividends_eur(db))
    profiles = etf_repo.all_profiles(db)
    rows = [enrich_holding(h, quotes, rates, dividends.get((h.account_id, h.ticker.upper())), profiles) for h in holdings]
    # Poids dans les positions listées (un compte ou tous) : le frontend ne refait pas la somme
    for row, weight in zip(rows, weights_pct([r.current_value_eur for r in rows]), strict=True):
        row.weight_pct = weight
    return rows
