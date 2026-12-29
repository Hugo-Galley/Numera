"""Dépenses de chaque catégorie, mois par mois et année par année (Bilan › Dépenses › Catégories)."""
from typing import Any

from sqlalchemy.orm import Session

from app.core.time import end_of_today
from app.domain.budget_period import period_key
from app.domain.category_roles import SAVINGS_ROLES
from app.domain.category_spending import default_year, spending_table
from app.repositories.analytics import spending as repo
from app.repositories.analytics.common import ticket_restaurant_account_ids
from app.repositories.budget.categories import list_all
from app.services.analytics.metrics.categories import category_ref, uncategorized
from app.services.budget.budget_period import current_period, periods_in_use
from app.services.comptes.exchange_rates import flow_rates


async def compute_category_spending(db: Session, year: int | None = None) -> dict[str, Any]:
    """Mêmes dépenses réelles que le budget de chaque mois : nettes des remboursements, parts de découpage déployées,
    sans virement interne ni catégorie d'épargne ou d'investissement."""
    current = current_period(db)
    end = end_of_today()
    periods = periods_in_use(db)
    month_of: dict[str, str] = {}
    fx = await flow_rates(db, None, end)

    amounts: dict[tuple[int | None, str], float] = {}
    for row in repo.category_day_rows(db, end, ticket_restaurant_account_ids(db)):
        month = month_of.get(row.day) or month_of.setdefault(row.day, period_key(periods, row.day))
        key = (row.category_id, month)
        amounts[key] = amounts.get(key, 0.0) + fx.convert(row.total, row.currency, row.day)

    used = {category_id for category_id, _ in amounts}
    categories = [
        c for c in list_all(db, include_archived=True)
        if c.id in used or (c.type == "depense" and not c.archived and c.role not in SAVINGS_ROLES)
    ]
    table = spending_table(amounts, categories, uncategorized(), year or default_year(amounts, current), current)
    items = [{**item, "category": category_ref(item["category"])} for item in table["items"]]
    return {**table, "base_currency": fx.currency, "items": items}
