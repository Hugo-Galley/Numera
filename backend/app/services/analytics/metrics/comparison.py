"""Comparaison de deux mois (page Comparaison) : mêmes chiffres que `/analytics/budget` et
`/analytics/expenses-by-category` pour chaque mois, écarts calculés ici (`domain/reports.py`)."""
from typing import Any

from sqlalchemy.orm import Session

from app.domain.reports import compare_categories, compare_values
from app.services.analytics.budget import compute_budget
from app.services.analytics.metrics.categories import compute_expenses_by_category


async def _period(db: Session, month: int, year: int) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    budget = await compute_budget(db, month, year)
    categories = await compute_expenses_by_category(db, month, year, None)
    figures = {
        "month": month,
        "year": year,
        "income": budget["revenus_totaux"],
        "expenses": budget["depenses_reelles"],
        "savings": budget["epargne_realisee"],
    }
    return figures, categories["items"]


async def compute_month_comparison(db: Session, month_a: int, year_a: int, month_b: int, year_b: int) -> dict[str, Any]:
    """Période A comparée à la période B : écart A − B et variation en % de B, globalement et par catégorie."""
    period_a, categories_a = await _period(db, month_a, year_a)
    period_b, categories_b = await _period(db, month_b, year_b)
    return {
        "period_a": period_a,
        "period_b": period_b,
        **{key: compare_values(period_a[key], period_b[key]) for key in ("income", "expenses", "savings")},
        "categories": compare_categories(categories_a, categories_b),
    }
