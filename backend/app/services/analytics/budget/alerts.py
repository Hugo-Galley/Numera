"""Alertes de plafonds : consommation mensuelle et annuelle des catégories plafonnées."""
from datetime import datetime

from sqlalchemy.orm import Session

from app.core.time import end_of_today
from app.domain.budget import budget_alert, sort_alerts, spending_by_category
from app.repositories.analytics import budget as repo
from app.repositories.analytics.common import ticket_restaurant_account_ids
from app.schemas.category import BudgetAlert
from app.services.budget.budget_period import period_bounds
from app.services.comptes.exchange_rates import flow_rates


async def compute_budget_alerts(db: Session, year: int, month: int, account_id: int | None = None) -> list[BudgetAlert]:
    categories = repo.capped_categories(db)
    if not categories:
        return []

    tr_accounts = ticket_restaurant_account_ids(db)
    start_month, end_month = period_bounds(db, year, month)
    # Cumul annuel « à ce jour » : jamais les saisies à venir (règle 12)
    start_year, end_year = datetime(year, 1, 1), min(datetime(year + 1, 1, 1), end_of_today())

    # Plafonds en euros : la consommation l'est aussi, même pour un compte en devise
    fx = await flow_rates(db, min(start_month, start_year), max(end_month, end_year))

    # Dépenses par catégorie en EUR (dépenses découpées : une ligne par part)
    monthly = spending_by_category(repo.category_spending_rows(db, start_month, end_month, account_id, tr_accounts), fx)
    annual = spending_by_category(repo.category_spending_rows(db, start_year, end_year, account_id, tr_accounts), fx)

    # Les versements comptent dans la catégorie « Investissement »
    inv_cat = repo.investment_category(db)
    if inv_cat:
        for (start, end), totals in (((start_month, end_month), monthly), ((start_year, end_year), annual)):
            rows = repo.budget_versements_by_currency(db, start, end, account_id)
            totals[inv_cat.id] = totals.get(inv_cat.id, 0.0) + fx.total(rows)

    return sort_alerts([
        budget_alert(cat, monthly.get(cat.id, 0.0), annual.get(cat.id, 0.0)) for cat in categories
    ])
