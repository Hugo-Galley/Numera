"""Inventaire Point Zéro et positions d'un compte : lecture enrichie, saisie de l'inventaire, PRU estimés.

Quantité, PRU et devise ne s'écrivent jamais sur une position : on modifie l'inventaire, puis
`rebuild_holdings` recalcule les positions (`portfolio_holdings` est dérivé).
"""
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleError, ConflictError, NotFoundError
from app.core.i18n import format_number, tr
from app.core.time import utcnow_naive
from app.domain.holdings import EPSILON, baseline_line_value_eur, normalize_ticker
from app.integrations.currency import get_exchange_rates
from app.models.account import Account
from app.models.holding_baseline_item import HoldingBaselineItem
from app.models.portfolio_holding import PortfolioHolding
from app.repositories.comptes import accounts as accounts_repo
from app.repositories.investissement import holdings as repo
from app.schemas.holding import (
    ApplyCostsRequest,
    BaselineHoldingItem,
    BaselineInventoryRequest,
    BaselinePreview,
    BaselinePreviewLineRead,
    BaselinePreviewRequest,
    CostEstimateRead,
    PortfolioHoldingCreate,
    PortfolioHoldingRead,
    PortfolioHoldingUpdate,
)
from app.services.investissement.holdings.cost_estimates import estimate_baseline_costs
from app.services.investissement.holdings.enrich import enrich_all
from app.services.investissement.holdings.rebuild import rebuild_holdings
from app.services.investissement.holdings.replay import trade_cutoff
from app.services.investissement.isin_resolution import copy_isins_to_profiles
from app.services.investissement.market.suggestions import suggest_holdings_from_notes


def _get_account(db: Session, account_id: int) -> Account:
    account = accounts_repo.get(db, account_id)
    if not account:
        raise NotFoundError(tr("errors.account_not_found"))
    return account


def _baseline_item(
    account_id: int, ticker: str, baseline_date: datetime, line: BaselineHoldingItem | PortfolioHoldingCreate
) -> HoldingBaselineItem:
    return HoldingBaselineItem(
        account_id=account_id,
        baseline_date=baseline_date,
        ticker=ticker,
        isin=line.isin.upper().strip() if line.isin else None,
        asset_name=line.asset_name.strip(),
        quantity=line.quantity,
        buy_price_avg=line.buy_price_avg or None,
        currency=line.currency.upper(),
        etf_profile_id=line.etf_profile_id,
        cost_basis_eur=line.cost_basis_eur or None,
    )


async def list_holdings(db: Session, account_id: int | None) -> list[PortfolioHoldingRead]:
    return await enrich_all(db, repo.list_all(db, account_id))


async def baseline_preview(payload: BaselinePreviewRequest) -> BaselinePreview:
    """Valeur EUR de l'inventaire saisi, ligne par ligne (`domain/holdings.py::baseline_line_value_eur`)."""
    rates = await get_exchange_rates("EUR")
    lines = []
    for line in payload.holdings:
        value, source = baseline_line_value_eur(
            line.quantity, line.current_price_eur, line.buy_price_avg, rates.get(line.currency.upper(), 0.0) or 0.0
        )
        lines.append(BaselinePreviewLineRead(ticker=line.ticker, value_eur=value, source=source))
    return BaselinePreview(total_eur=round(sum(line.value_eur for line in lines), 2), lines=lines)


async def suggestions(db: Session, account_id: int) -> list[dict[str, Any]]:
    """Titres suggérés pour l'inventaire Point Zéro d'après les libellés des anciennes opérations."""
    _get_account(db, account_id)
    return await suggest_holdings_from_notes(db, account_id)


async def cost_estimates(db: Session, account_id: int) -> list[CostEstimateRead]:
    _get_account(db, account_id)
    return [
        CostEstimateRead(
            ticker=e.ticker, asset_name=e.asset_name, quantity=e.quantity, currency=e.currency,
            current_cost=e.current_cost, estimate=e.estimate, buys=e.buys,
            bought_quantity=round(e.bought_quantity, 6), sold_quantity=round(e.sold_quantity, 6),
            coverage=round(e.coverage, 4) if e.coverage is not None else None,
            first_buy=e.first_buy.isoformat() if e.first_buy else None,
            method=e.method, amount_only_buys=e.amount_only_buys,
        )
        for e in await estimate_baseline_costs(db, account_id)
    ]


async def _rebuild_and_list(db: Session, account_id: int) -> list[PortfolioHoldingRead]:
    db.flush()
    await rebuild_holdings(db, account_id)
    db.commit()
    return await enrich_all(db, repo.list_all(db, account_id))


async def apply_costs(db: Session, payload: ApplyCostsRequest) -> list[PortfolioHoldingRead]:
    """Enregistre les PRU validés dans l'inventaire Point Zéro, puis recalcule les positions."""
    _get_account(db, payload.account_id)
    items = {i.ticker: i for i in repo.baseline_items(db, payload.account_id)}
    for line in payload.items:
        item = items.get(normalize_ticker(line.ticker))
        if item is None:
            raise BusinessRuleError(tr("errors.ticker_not_in_inventory", ticker=line.ticker))
        item.buy_price_avg = line.buy_price_avg
    return await _rebuild_and_list(db, payload.account_id)


async def set_baseline(db: Session, payload: BaselineInventoryRequest) -> list[PortfolioHoldingRead]:
    """Remplace l'inventaire Point Zéro, daté de `payload.date` (maintenant par défaut)."""
    account = _get_account(db, payload.account_id)
    baseline_date = payload.date or utcnow_naive()
    kept_costs = {i.ticker: i.cost_basis_eur for i in repo.baseline_items(db, payload.account_id)}
    repo.delete_baseline(db, payload.account_id)
    account.holdings_baseline_date = baseline_date

    by_ticker: dict[str, HoldingBaselineItem] = {}
    for item in payload.holdings:
        if item.quantity <= 0:
            continue
        ticker = normalize_ticker(item.ticker)
        entry = _baseline_item(payload.account_id, ticker, baseline_date, item)
        if "cost_basis_eur" not in item.model_fields_set:
            entry.cost_basis_eur = kept_costs.get(ticker)  # ré-enregistrer l'inventaire ne perd pas le coût saisi
        by_ticker[ticker] = entry
    repo.add_baseline_items(db, list(by_ticker.values()))
    return await _rebuild_and_list(db, payload.account_id)


async def create_holding(db: Session, payload: PortfolioHoldingCreate) -> PortfolioHoldingRead:
    """Ajoute une ligne à l'inventaire Point Zéro du compte, datée de maintenant."""
    _get_account(db, payload.account_id)
    ticker = normalize_ticker(payload.ticker)
    repo.delete_baseline(db, payload.account_id, ticker)
    repo.add_baseline_items(db, [_baseline_item(payload.account_id, ticker, utcnow_naive(), payload)])
    db.flush()
    await rebuild_holdings(db, payload.account_id)
    db.commit()

    holding = repo.holding(db, payload.account_id, ticker)
    if holding is None:
        raise BusinessRuleError(tr("errors.holding_zero_nothing_to_add"))
    return (await enrich_all(db, [holding]))[0]


async def update_holding(db: Session, holding_id: int, payload: PortfolioHoldingUpdate) -> PortfolioHoldingRead:  # noqa: PLR0912 - antérieur à l'activation de la règle ; à découper au prochain changement
    """Métadonnées modifiées directement ; quantité, PRU, devise via la ligne d'inventaire du titre."""
    holding = repo.get(db, holding_id)
    if not holding:
        raise NotFoundError(tr("errors.holding_not_found"))
    if payload.ticker is not None and normalize_ticker(payload.ticker) != holding.ticker:
        raise BusinessRuleError(tr("errors.holding_ticker_locked"))
    if "held_for" in payload.model_fields_set:
        _set_held_for(holding, payload.held_for, payload.held_for_quantity)

    item = repo.baseline_item(db, holding.account_id, holding.ticker)
    if payload.isin is not None:
        holding.isin = payload.isin.upper().strip() if payload.isin else None
    if payload.asset_name is not None:
        holding.asset_name = payload.asset_name.strip()
    if payload.etf_profile_id is not None:
        holding.etf_profile_id = payload.etf_profile_id
    if "pays_dividends" in payload.model_fields_set:
        holding.pays_dividends = payload.pays_dividends
    if item is not None:
        item.isin, item.asset_name, item.etf_profile_id = holding.isin, holding.asset_name, holding.etf_profile_id

    if {"quantity", "buy_price_avg", "currency", "cost_basis_eur"} & payload.model_fields_set:
        if item is None:
            raise BusinessRuleError(
                tr("errors.holding_from_operations_only")
            )
        if payload.quantity is not None:
            item.quantity = payload.quantity
        if "buy_price_avg" in payload.model_fields_set:
            item.buy_price_avg = payload.buy_price_avg or None
        if payload.currency is not None:
            item.currency = payload.currency.upper()
        if "cost_basis_eur" in payload.model_fields_set:
            item.cost_basis_eur = payload.cost_basis_eur or None
        db.flush()
        await rebuild_holdings(db, holding.account_id)

    if payload.isin:
        db.flush()
        copy_isins_to_profiles(db, commit=False)
    db.commit()
    holding = repo.get(db, holding_id)
    if holding is None:
        raise BusinessRuleError(tr("errors.holding_now_zero"))
    return (await enrich_all(db, [holding]))[0]


def _set_held_for(holding: PortfolioHolding, held_for: str | None, quantity: float | None) -> None:
    """Attribue la position (ou `quantity` parts) à un tiers ; sans nom, elle redevient entièrement à soi."""
    if held_for and quantity is not None and quantity > holding.quantity + EPSILON:
        raise BusinessRuleError(tr("errors.holding_held_for_quantity_too_high", quantity=format_number(holding.quantity)))
    holding.held_for = held_for
    holding.held_for_quantity = quantity if held_for else None


async def delete_holding(db: Session, holding_id: int) -> None:
    """Retire le titre de l'inventaire Point Zéro (refusé s'il reste des opérations sur ce titre)."""
    holding = repo.get(db, holding_id)
    if not holding:
        raise NotFoundError(tr("errors.holding_not_found"))
    cutoff = trade_cutoff(db, holding.account_id, holding.ticker)
    if repo.later_trade_exists(db, holding.account_id, holding.ticker, cutoff):
        raise ConflictError(tr("errors.holding_has_later_operations"))
    account_id = holding.account_id
    repo.delete_baseline(db, account_id, holding.ticker)
    db.flush()
    await rebuild_holdings(db, account_id)
    db.commit()
