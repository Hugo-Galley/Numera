"""Valeur, plus-values et performance d'un compte titres, calculées depuis les positions et les opérations.

Règles et constantes : `domain/portfolio.py` ; XIRR / TWR : `domain/performance.py`. Le calcul lit la base
et les cours stockés (`security_prices`), étape par étape : positions, flux, ouverture, revenus, courbe.
"""
from datetime import date as date_type
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.core.i18n import tr
from app.core.time import now_local
from app.domain.currency import convert, eur_or_none, to_eur
from app.domain.holdings import EPSILON
from app.domain.performance import max_drawdown, twr, xirr
from app.domain.portfolio import MIN_XIRR_DAYS, PRE_INVENTORY_RATIO, uses_positions
from app.integrations.currency import CurrencyConversionError, get_exchange_rates
from app.models.account import Account
from app.models.balance_snapshot import BalanceSnapshot
from app.repositories.comptes import balances
from app.repositories.investissement import portfolio as repo
from app.services.investissement.holdings.replay import replay_account
from app.services.investissement.market.quotes import get_market_quotes, persist_fetched_prices
from app.services.investissement.portfolio import cache
from app.services.investissement.portfolio.books import FxBook, PriceBook, ensure_history
from app.services.investissement.portfolio.cash import Capital, anchor_on_inventory, capital
from app.services.investissement.portfolio.history import history_series
from app.services.investissement.portfolio.income import DividendIncome, dividend_totals, fees_eur, realized_summary
from app.services.investissement.portfolio.opening import inventory_cost, inventory_values, opening_value
from app.services.investissement.portfolio.positions import PositionsValuation, value_positions


def _account_rates(rates: dict[str, float], currency: str) -> dict[str, float]:
    """Taux courants, après avoir vérifié que la devise du compte en a un (sinon pas de valorisation)."""
    if eur_or_none(1.0, currency, rates) is None:
        raise CurrencyConversionError(currency, "EUR")
    return rates


def _performance(cap: Capital, baseline_date: datetime | None, opening: float, value: float, cash: float,
                 currency: str, warnings: list[str]) -> tuple[float | None, bool]:
    """Performance simple et fiabilité : des versements antérieurs à l'inventaire sans Point Zéro valorisé sont
    comptés dans le capital investi alors que la valeur ne contient que l'inventaire et ce qui suit → gain et
    XIRR aberrants."""
    net_invested = cap.reference_value + cap.external_total
    gain = value - net_invested
    performance_pct = gain / net_invested * 100.0 if net_invested > 0 else None
    unreliable = False
    if cap.reference is None and baseline_date is not None:
        before_inventory = sum(e.external for e in cap.flow_events if e.date <= baseline_date)
        if before_inventory > PRE_INVENTORY_RATIO * max(opening, 1.0):
            unreliable = True
            performance_pct = None
            warnings.append(tr(
                "portfolio.warn_pre_inventory", before=f"{before_inventory:,.0f}", opening=f"{opening:,.0f}", currency=currency,
            ))
    if cash < -0.01 * max(value, 1.0):
        warnings.append(tr("portfolio.warn_negative_cash"))
    return performance_pct, unreliable


def _xirr(cap: Capital, value: float, today_day: date_type, enabled: bool) -> tuple[list[tuple[date_type, float]], float | None, int]:
    """XIRR : valeur d'ouverture, flux externes, puis valeur actuelle. Renvoie (flux, XIRR, durée en jours)."""
    xirr_flows: list[tuple[date_type, float]] = []
    start_value = cap.xirr_reference_value if cap.xirr_reference_value is not None else cap.reference_value
    if cap.reference_date is not None and start_value > 0:
        xirr_flows.append((cap.reference_date.date(), -start_value))
    xirr_flows += [(e.date.date(), -e.external) for e in cap.flow_events]
    xirr_flows.append((today_day, value))
    first_flow_day = min((d for d, _ in xirr_flows), default=today_day)
    period_days = (today_day - first_flow_day).days
    # Annualiser une période de quelques jours produit des valeurs absurdes (« 49950 % ») : pas de XIRR
    return xirr_flows, (xirr(xirr_flows) if enabled and period_days >= MIN_XIRR_DAYS else None), period_days


def _third_party_shares(lines: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Valeur et coût EUR des positions détenues pour chaque tiers, par nom."""
    shares: dict[str, dict[str, Any]] = {}
    for line in lines:
        if line["held_for"] and line["held_for_value_eur"] > 0:
            share = shares.setdefault(line["held_for"], {"held_for": line["held_for"], "value_eur": 0.0, "cost_eur": 0.0})
            share["value_eur"] += line["held_for_value_eur"]
            share["cost_eur"] += line["held_for_cost_eur"]
    return [{**s, "value_eur": round(s["value_eur"], 2), "cost_eur": round(s["cost_eur"], 2)}
            for s in sorted(shares.values(), key=lambda s: s["held_for"])]


def _result(account: Account, rates: dict[str, float], valued: bool, baseline_date: datetime | None, positions: PositionsValuation,
            figures: dict[str, Any], realized: tuple[dict[int, dict[str, Any]], float, int], dividends: DividendIncome,
            history: tuple[list[dict[str, Any]] | None, list[tuple[date_type, float, float]], list[dict[str, Any]] | None],
            latest_snapshot: BalanceSnapshot | None,
            warnings: list[str], xirr_flows: list[tuple[date_type, float]]) -> dict[str, Any]:
    """Dictionnaire de sortie (voir `schemas/portfolio.py::PortfolioRead`) ; montants arrondis au centime."""
    value, cash, net_invested, gain = figures["value"], figures["cash"], figures["net_invested"], figures["gain"]
    realized_by_year, realized_total, realized_unknown = realized
    series, twr_points, reconciliation = history
    twr_value = twr(twr_points)

    def eur(amount: float) -> float:
        return to_eur(amount, account.currency, rates)

    return {
        "account_id": account.id,
        "account_name": account.name,
        "held_for": account.held_for,
        "currency": account.currency,
        "valued_by_positions": valued,
        "value_source": "positions" if valued else "snapshot",
        "baseline_date": baseline_date.isoformat() if baseline_date else None,
        "value": round(value, 2),
        "value_eur": round(eur(value), 2),
        "positions_value_eur": round(positions.value_eur, 2),
        # Part de la valeur détenue pour des tiers (positions attribuées) : le reste, `own_value_eur`, est à soi
        "own_value_eur": round(eur(value) - positions.third_party_value_eur, 2),
        "third_party_shares": _third_party_shares(positions.lines),
        "_third_party_cost_eur": positions.third_party_cost_eur,
        "_third_party_unrealized_eur": positions.third_party_unrealized_eur,
        "cash": round(cash, 2),
        "net_invested": round(net_invested, 2),
        "net_invested_eur": round(eur(net_invested), 2),
        "gain": round(gain, 2),
        "gain_eur": round(eur(gain), 2),
        "performance_pct": round(figures["performance_pct"], 2) if figures["performance_pct"] is not None else None,
        "xirr_pct": round(figures["xirr"] * 100.0, 2) if figures["xirr"] is not None else None,
        "performance_unreliable": figures["unreliable"],
        "twr_pct": round(twr_value * 100.0, 2) if twr_value is not None else None,
        "period_days": figures["period_days"],
        "unrealized_eur": round(positions.unrealized_eur, 2) if positions.unrealized_cost_eur else None,
        "unrealized_pct": round(positions.unrealized_eur / positions.unrealized_cost_eur * 100.0, 2) if positions.unrealized_cost_eur else None,
        "fx_effect_eur": round(positions.fx_effect_eur, 2) if positions.unrealized_cost_eur else None,
        "discount_eur": round(positions.discount_eur, 2) if positions.discount_eur > EPSILON else None,
        "market_gain_eur": round(positions.unrealized_eur - positions.discount_eur, 2) if positions.discount_eur > EPSILON else None,
        "lines_without_cost": [ln["ticker"] for ln in positions.lines if ln["cost_eur"] is None],
        "realized_eur": round(realized_total, 2),
        "realized_unknown_sales": realized_unknown,
        "realized_by_year": [
            {**entry, "realized_eur": round(entry["realized_eur"], 2), "proceeds_eur": round(entry["proceeds_eur"], 2)}
            for entry in sorted(realized_by_year.values(), key=lambda e: e["year"], reverse=True)
        ],
        "dividends_eur": round(dividends.net, 2),
        "dividends_12m_eur": round(dividends.last_12m, 2),
        "withholding_eur": round(dividends.withholding, 2),
        "_own_dividends_eur": dividends.own_net,
        "_own_dividends_12m_eur": dividends.own_last_12m,
        "fees_eur": round(figures["fees"], 2),
        "lines": positions.lines,
        "stale_tickers": positions.stale,
        "snapshot": (
            {"date": latest_snapshot.date.isoformat(), "value": round(latest_snapshot.current_value, 2)}
            if latest_snapshot
            else None
        ),
        "reconciliation": reconciliation,
        "history": series,
        "drawdown": max_drawdown(twr_points),
        "warnings": warnings,
        "_xirr_flows_eur": [(d, eur(a)) for d, a in xirr_flows],
        "_twr_points_eur": [(d, eur(v), eur(f)) for d, v, f in twr_points],
    }


async def compute_portfolio(db: Session, account: Account, *, fetch: bool = True, history: bool = True) -> dict[str, Any]:
    """Indicateurs complets d'un compte (voir `schemas/portfolio.py::PortfolioRead`), via le cache bref de `cache.py`."""
    entry_key = cache.key(db, account.id, fetch, history)
    cached = cache.get(entry_key)
    if cached is not None:
        return cached
    started_at = cache.generation()
    result = await _compute_portfolio(db, account, fetch=fetch, history=history)
    cache.put(entry_key, result, started_at)
    return result


async def _compute_portfolio(db: Session, account: Account, *, fetch: bool, history: bool) -> dict[str, Any]:
    today = now_local()
    today_day = today.date()
    currency = account.currency
    rates = _account_rates(await get_exchange_rates("EUR"), currency)
    fx = FxBook(db)
    replay = await replay_account(db, account.id)
    baseline_date = replay.baseline_date
    valued = uses_positions(account, replay)
    warnings: list[str] = []

    holdings_meta = repo.holdings_meta(db, account.id)
    tickers = sorted(t for t, p in replay.positions.items() if p.quantity > EPSILON)
    quotes = await get_market_quotes(tickers, db=db) if tickers else {}
    persist_fetched_prices(db)
    positions = await value_positions(replay, tickers, quotes, fx, holdings_meta)
    if positions.unpriced:
        warnings.append(tr("portfolio.warn_no_quote", tickers=", ".join(positions.unpriced)))

    cap = capital(db, account.id, baseline_date)
    book = PriceBook()
    history_start = baseline_date.date() if baseline_date else (cap.events[0].date.date() if cap.events else today_day)
    all_tickers = sorted(set(replay.positions) | set(replay.baseline) | {t for _, t, _ in replay.quantity_events})
    await ensure_history(db, book, all_tickers, history_start, fetch)
    line_values, opening_approx = await inventory_values(replay, book, fx, currency)
    opening, opening_cash = opening_value(db, account.id, baseline_date, sum(line_values.values()))
    if opening_approx:
        warnings.append(tr("portfolio.warn_zero_point_quotes"))
    cost, without_cost = await inventory_cost(replay, fx, currency, line_values)
    anchored = anchor_on_inventory(cap, baseline_date, opening, cost + opening_cash if cost is not None else None)
    if anchored and without_cost:
        warnings.append(tr("portfolio.warn_missing_cost", tickers=", ".join(sorted(without_cost))))

    cash = opening_cash + sum(e.cash for e in cap.events)
    value = convert(positions.value_eur, "EUR", currency, rates) + cash
    net_invested = cap.reference_value + cap.external_total
    performance_pct, unreliable = _performance(cap, baseline_date, opening, value, cash, currency, warnings)

    realized = realized_summary(replay)
    dividends = await dividend_totals(db, account.id, today, holdings_meta.values())
    fees = await fees_eur(db, account.id, baseline_date, currency, fx)

    series = reconciliation = None
    twr_points: list[tuple[date_type, float, float]] = []
    history_missing = [t for t in all_tickers if not book.has(t)]
    if history and baseline_date is not None and valued and not history_missing:
        series, twr_points, reconciliation = await history_series(
            db, account.id, replay, book, fx, cap, opening_cash, value, today_day, currency, baseline_date
        )
    elif history and valued and history_missing:
        warnings.append(tr("portfolio.warn_history_missing", tickers=", ".join(history_missing)))

    xirr_flows, xirr_value, period_days = _xirr(cap, value, today_day, valued and not unreliable)
    figures = {
        "value": value, "cash": cash, "net_invested": net_invested, "gain": value - net_invested,
        "performance_pct": performance_pct, "xirr": xirr_value, "unreliable": unreliable,
        "period_days": period_days, "fees": fees,
    }
    return _result(account, rates, valued, baseline_date, positions, figures, realized, dividends,
                   (series, twr_points, reconciliation), balances.latest_snapshot(db, account.id), warnings, xirr_flows)


async def positions_values_eur(db: Session, accounts: list[Account]) -> dict[int, tuple[float, float]]:
    """Valeur actuelle en EUR (positions × cours + espèces, hors parts détenues pour un tiers) des comptes valorisés
    par leurs positions, avec la valeur des parts détenues pour des tiers : `{id: (à soi, tiers)}`.

    Source unique pour toute vue qui affiche la valeur courante d'un compte titres (patrimoine,
    budget, investissements) : les autres comptes restent valorisés par relevé ou solde.
    """
    values: dict[int, tuple[float, float]] = {}
    for account in accounts:
        # Seuls les comptes titres / assurance-vie en mode « positions » sont rejoués (aucune requête pour les autres)
        if account.type not in ("investissement", "assurance_vie") or account.valuation_mode != "positions":
            continue
        if uses_positions(account, await replay_account(db, account.id)):
            # Seule la part à soi : les positions détenues pour un tiers sortent du patrimoine
            portfolio = await compute_portfolio(db, account, history=False)
            values[account.id] = (portfolio["own_value_eur"], round(portfolio["value_eur"] - portfolio["own_value_eur"], 2))
    return values
