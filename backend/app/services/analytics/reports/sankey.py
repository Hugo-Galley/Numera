"""Sankey du mois : revenus → budget → investissements, épargne et dépenses par catégorie."""
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.core.i18n import tr
from app.domain.currency import to_eur
from app.domain.reports import sankey_graph
from app.integrations.currency import get_exchange_rates
from app.repositories.analytics import reports as repo
from app.repositories.analytics.common import ticket_restaurant_account_ids
from app.services.analytics.budget import compute_budget
from app.services.budget.budget_period import period_bounds


async def compute_sankey(db: Session, month: int, year: int, account_id: int | None = None) -> dict[str, Any]:
    start, end = period_bounds(db, year, month)
    rates = await get_exchange_rates("EUR")
    budget_data = await compute_budget(month=month, year=year, account_id=account_id, db=db)
    tr_accounts = set() if account_id else ticket_restaurant_account_ids(db)

    # Dépenses par catégorie (Investissement/Epargne à part : nœud des investissements)
    cat_expenses: dict[str, Any] = {}
    for row in repo.sankey_expense_rows(db, start, end, account_id, tr_accounts):
        cid = row.Category.id
        if cid not in cat_expenses:
            cat_expenses[cid] = {"obj": row.Category, "total": 0.0}
        cat_expenses[cid]["total"] += to_eur(row.total, row.currency, rates)

    income_sources, total_income = _income_sources(db, start, end, account_id, tr_accounts, rates)
    return sankey_graph(income_sources, total_income, budget_data["investissements_du_mois"], cat_expenses)


def _income_sources(db: Session, start: datetime, end: datetime, account_id: int | None, tr_accounts: set[int],
                    rates: dict[str, Any]) -> tuple[list[dict[str, Any]], float]:
    income_sources = []
    total_income = 0.0
    for row in repo.sankey_income_rows(db, start, end, account_id, tr_accounts):
        name = row.Category.name if row.Category else tr("reports.sankey.other_income")
        color = row.Category.color if row.Category else "#10b981"
        val = to_eur(row.total, row.currency, rates)
        if val > 0:
            income_sources.append({"name": name, "total": val, "color": color})
            total_income += val
    div_total = 0.0
    for curr, amt in repo.dividend_rows(db, start, end, account_id):
        div_total += to_eur(amt, curr, rates)
    if div_total > 0:
        income_sources.append({"name": tr("reports.sankey.dividends"), "total": div_total, "color": "#10b981"})
        total_income += div_total
    return income_sources, total_income
