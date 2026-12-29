"""Métriques : tags, dépenses par catégorie, top marchands, flux d'un compte, kpi-history, timeseries, calendrier."""
from app.services.analytics.metrics.account_flow import compute_account_flow_summary
from app.services.analytics.metrics.calendar import compute_calendar
from app.services.analytics.metrics.categories import compute_expenses_by_category, compute_top_merchants
from app.services.analytics.metrics.category_spending import compute_category_spending
from app.services.analytics.metrics.comparison import compute_month_comparison
from app.services.analytics.metrics.kpi_history import compute_kpi_history
from app.services.analytics.metrics.merchant_spending import compute_merchant_spending
from app.services.analytics.metrics.tags import compute_tags
from app.services.analytics.metrics.timeseries import compute_timeseries

__all__ = [
    "compute_account_flow_summary",
    "compute_calendar",
    "compute_category_spending",
    "compute_expenses_by_category",
    "compute_kpi_history",
    "compute_merchant_spending",
    "compute_month_comparison",
    "compute_tags",
    "compute_timeseries",
    "compute_top_merchants",
]
