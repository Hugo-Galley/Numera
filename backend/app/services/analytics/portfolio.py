"""Portefeuille titres : comptes valorisés par positions et synthèse (valeur, plus-values, dividendes, XIRR)."""
from datetime import date
from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleError, NotFoundError
from app.core.i18n import tr
from app.core.time import today_local
from app.domain.performance import combine_points, max_drawdown
from app.domain.portfolio import annualized_return, uses_positions
from app.repositories.analytics import investments as repo
from app.repositories.comptes import accounts as accounts_repo
from app.schemas.portfolio import PortfolioOverview, PortfolioRead, ThirdPartyHolding
from app.services.investissement.holdings.replay import replay_account
from app.services.investissement.portfolio import compute_portfolio


async def valued_accounts(db: Session, *, history: bool = False, third_party: bool = False) -> list[dict[str, Any]]:
    """Indicateurs des comptes titres actifs valorisés par leurs positions : ceux à soi, ou ceux détenus pour un tiers."""
    results = []
    for account in repo.securities_accounts(db, third_party=third_party):
        if uses_positions(account, await replay_account(db, account.id)):
            results.append(await compute_portfolio(db, account, history=history))  # noqa: PERF401 - awaits séquentiels sur la même session
    return results


def _net_invested(account: dict[str, Any]) -> float:
    """Capital investi à soi : le coût des positions détenues pour un tiers en sort."""
    return float(account["net_invested_eur"] - account["_third_party_cost_eur"])


def _overall_performance(accounts: list[dict[str, Any]]) -> tuple[float | None, float | None]:
    """(performance simple, XIRR) en % de l'ensemble, sur les seuls comptes dont la performance est fiable : les autres
    n'en affichent aucune, elle fausserait la synthèse, la prévision et FIRE."""
    reliable = [a for a in accounts if not a["performance_unreliable"]]
    invested = sum(_net_invested(a) for a in reliable)
    value = sum(a["own_value_eur"] for a in reliable)
    # Valeurs finales : un flux positif par compte à la même date, on les additionne par jour
    merged: dict[date, float] = {}
    for a in reliable:
        for day, amount in a["_xirr_flows_eur"]:
            merged[day] = merged.get(day, 0.0) + amount
    rate, _ = annualized_return(sorted(merged.items()), today_local())
    return (
        round((value - invested) / invested * 100.0, 2) if invested > 0 else None,
        round(rate * 100.0, 2) if rate is not None else None,
    )


async def portfolio_overview(db: Session, *, with_drawdown: bool = True) -> PortfolioOverview:
    """Somme des comptes titres valorisés par positions : valeur, plus-values latente/réalisée, dividendes, XIRR,
    pire baisse de l'ensemble (courbes des comptes réunies, sans être renvoyées).

    `with_drawdown=False` évite de reconstituer les courbes quand seul le XIRR compte (prévision de patrimoine).
    """
    accounts = await valued_accounts(db, history=with_drawdown)
    drawdown = max_drawdown(combine_points([a["_twr_points_eur"] for a in accounts if a["_twr_points_eur"]]))
    # Part à soi : les positions détenues pour un tiers sortent de la valeur, de leur coût et de leur plus-value
    net_invested = sum(_net_invested(a) for a in accounts)
    value = sum(a["own_value_eur"] for a in accounts)
    unrealized = [a["unrealized_eur"] - a["_third_party_unrealized_eur"] for a in accounts if a["unrealized_eur"] is not None]

    years: dict[int, dict[str, Any]] = {}
    for a in accounts:
        for y in a["realized_by_year"]:
            agg = years.setdefault(y["year"], {"year": y["year"], "realized_eur": 0.0, "proceeds_eur": 0.0, "sales": 0})
            agg["realized_eur"] += y["realized_eur"]
            agg["proceeds_eur"] += y["proceeds_eur"]
            agg["sales"] += y["sales"]

    performance_pct, xirr_pct = _overall_performance(accounts)

    return PortfolioOverview(
        accounts=[PortfolioRead(**{**a, "history": None, "reconciliation": None}) for a in accounts],
        third_party_accounts=[PortfolioRead(**a) for a in await valued_accounts(db, third_party=True)],
        third_party_holdings=[
            ThirdPartyHolding(**share, account_id=a["account_id"], account_name=a["account_name"])
            for a in accounts for share in a["third_party_shares"]
        ],
        value_eur=round(value, 2),
        net_invested_eur=round(net_invested, 2),
        gain_eur=round(value - net_invested, 2),
        performance_pct=performance_pct,
        xirr_pct=xirr_pct,
        drawdown=drawdown,
        unrealized_eur=round(sum(unrealized), 2) if unrealized else None,
        realized_eur=round(sum(a["realized_eur"] for a in accounts), 2),
        realized_by_year=[
            {**y, "realized_eur": round(y["realized_eur"], 2), "proceeds_eur": round(y["proceeds_eur"], 2)}
            for y in sorted(years.values(), key=lambda e: e["year"], reverse=True)
        ],
        dividends_eur=round(sum(a["_own_dividends_eur"] for a in accounts), 2),
        dividends_12m_eur=round(sum(a["_own_dividends_12m_eur"] for a in accounts), 2),
        fees_eur=round(sum(a["fees_eur"] for a in accounts), 2),
    )


async def portfolio_account(db: Session, account_id: int) -> PortfolioRead:
    """Valeur calculée (positions × cours + espèces), plus-values, XIRR/TWR, courbe reconstituée et rapprochement."""
    account = accounts_repo.get(db, account_id)
    if not account:
        raise NotFoundError(tr("errors.account_not_found"))
    if account.type not in ("investissement", "assurance_vie"):
        raise BusinessRuleError(tr("errors.account_must_be_investment"))
    return PortfolioRead(**await compute_portfolio(db, account))
