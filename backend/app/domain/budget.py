"""Formules du budget (sans base) : taux d'épargne, jours écoulés, alertes de plafond."""
from collections.abc import Iterable
from datetime import datetime, timedelta
from typing import Any

from app.domain.currency import FlowRates
from app.schemas.category import BudgetAlert


def savings_rate(revenus: float, depenses_reelles: float) -> float:
    """Taux d'épargne en %, plafonné à ±100 ; 0 sans revenu."""
    if revenus <= 0:
        return 0.0
    return max(min((revenus - depenses_reelles) / revenus * 100.0, 100.0), -100.0)


def elapsed_days(start: datetime, end: datetime, now: datetime) -> int:
    """Jours écoulés d'une période, arrêtés à demain pour la période en cours (au moins 1)."""
    return max((min(end.date(), now.date() + timedelta(days=1)) - start.date()).days, 1)


def spending_by_category(rows: Iterable[Any], fx: FlowRates,
                         totals: dict[int | None, float] | None = None) -> dict[int | None, float]:
    """Cumule des lignes (`category_id`, `currency`, `day`, `total`) par catégorie, chacune au taux de son jour."""
    totals = {} if totals is None else totals
    for row in rows:
        totals[row.category_id] = totals.get(row.category_id, 0.0) + fx.convert(row.total, row.currency, row.day)
    return totals


def budget_alert(category: Any, monthly_spent: float, annual_spent: float) -> BudgetAlert:
    """Consommation d'une catégorie plafonnée (ratio None sans plafond)."""
    return BudgetAlert(
        category_id=category.id,
        category_name=category.name,
        category_icon=category.icon,
        category_color=category.color,
        monthly_limit=category.monthly_limit,
        annual_limit=category.annual_limit,
        monthly_spent=round(monthly_spent, 2),
        annual_spent=round(annual_spent, 2),
        monthly_ratio=(monthly_spent / category.monthly_limit) if category.monthly_limit else None,
        annual_ratio=(annual_spent / category.annual_limit) if category.annual_limit else None,
    )


def sort_alerts(alerts: list[BudgetAlert]) -> list[BudgetAlert]:
    """Alertes triées par ratio le plus élevé (mensuel ou annuel) d'abord, tri stable."""
    alerts.sort(key=lambda a: max(a.monthly_ratio or 0, a.annual_ratio or 0), reverse=True)
    return alerts
