"""Sankey du mois : revenus → budget → investissements, mis de côté, reste sur le compte et dépenses par catégorie."""
from datetime import datetime
from types import SimpleNamespace
from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.core.i18n import tr
from app.domain.currency import FlowRates
from app.domain.reports import sankey_graph
from app.domain.set_aside import SetAside
from app.repositories.analytics import budget as budget_repo
from app.repositories.analytics import reports as repo
from app.repositories.analytics.common import ticket_restaurant_account_ids
from app.repositories.comptes import accounts as accounts_repo
from app.services.analytics.metrics.categories import uncategorized
from app.services.analytics.reports.set_aside import compute_set_aside
from app.services.budget.budget_period import period_bounds
from app.services.comptes.exchange_rates import flow_rates


async def compute_sankey(db: Session, month: int, year: int, account_id: int | None = None) -> dict[str, Any]:
    start, end = period_bounds(db, year, month)
    fx = await flow_rates(db, start, end, account_id)
    account = accounts_repo.get(db, account_id) if account_id else None
    if account_id and account is None:
        raise NotFoundError(tr("errors.account_not_found"))
    tr_accounts = set() if account_id else ticket_restaurant_account_ids(db)

    # Dépenses par catégorie (épargne et investissement à part : `compute_set_aside`)
    cat_expenses: dict[str, Any] = {}
    for row in repo.sankey_expense_rows(db, start, end, account_id, tr_accounts):
        category = row.Category or uncategorized()
        if category.id not in cat_expenses:
            cat_expenses[category.id] = {"obj": category, "total": 0.0}
        cat_expenses[category.id]["total"] += fx.convert(row.total, row.currency, row.day)

    income_sources, total_income = _income_sources(db, start, end, account_id, tr_accounts, fx)
    aside = compute_set_aside(db, start, end, account, fx, tr_accounts)
    rest_name = None
    if account and account.type != "courant":  # un livret ou un placement garde ce qui lui reste : c'est de l'épargne
        aside = SetAside(invested=aside.invested + aside.savings)
        rest_name = tr("reports.sankey.savings")
    if account_id:  # compte de placement : un versement y entre (il n'en sort pas), un retrait en sort
        deposits = budget_repo.account_investment_sum(db, account_id, start, end, "versement")
        withdrawals = budget_repo.account_investment_sum(db, account_id, start, end, "retrait")
        if deposits > 0:
            income_sources.append({"name": tr("reports.sankey.deposits"), "total": deposits, "color": "#6366f1"})
            total_income += deposits
        cat_expenses["withdrawals"] = {"obj": _withdrawals_node(), "total": withdrawals}
    return {**sankey_graph(income_sources, total_income, aside, cat_expenses, rest_name), "base_currency": fx.currency}


def _withdrawals_node() -> SimpleNamespace:
    return SimpleNamespace(id=None, name=tr("reports.sankey.withdrawals"), color="#94a3b8", category_group=None)


def _income_sources(db: Session, start: datetime, end: datetime, account_id: int | None, tr_accounts: set[int],
                    fx: FlowRates) -> tuple[list[dict[str, Any]], float]:
    by_category: dict[int | None, dict[str, Any]] = {}
    for row in repo.sankey_income_rows(db, start, end, account_id, tr_accounts):
        name = row.Category.name if row.Category else tr("reports.sankey.other_income")
        color = row.Category.color if row.Category else "#10b981"
        source = by_category.setdefault(row.Category.id if row.Category else None, {"name": name, "total": 0.0, "color": color})
        source["total"] += fx.convert(row.total, row.currency, row.day)
    income_sources = [source for source in by_category.values() if source["total"] > 0]
    total_income = sum(source["total"] for source in income_sources)
    div_total = fx.total(repo.dividend_rows(db, start, end, account_id))
    if div_total > 0:
        income_sources.append({"name": tr("reports.sankey.dividends"), "total": div_total, "color": "#10b981"})
        total_income += div_total
    return income_sources, total_income
