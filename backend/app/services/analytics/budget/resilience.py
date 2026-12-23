"""Résilience : mois d'autonomie couverts par l'épargne liquide."""

from typing import Any

from sqlalchemy.orm import Session

from app.services.analytics.budget.summary import compute_budget
from app.services.budget.budget_period import current_period

RESILIENCE_WINDOW_MONTHS = 6


async def compute_resilience(db: Session, year: int, month: int, window: int = RESILIENCE_WINDOW_MONTHS) -> dict[str, Any]:
    """Mois d'autonomie = épargne liquide ÷ dépenses réelles mensuelles moyennes.

    La moyenne porte sur les `window` derniers mois budgétaires **complets** ayant des dépenses : le mois en
    cours (mois de paie compris ; incomplet, parfois sans salaire) faussait l'indice quand il servait de référence.
    """
    current_year, current_month = current_period(db)
    last_complete = current_year * 12 + (current_month - 1) - 1
    index = min(year * 12 + (month - 1), last_complete)

    expenses: list[float] = []
    for offset in range(window):
        y, m = divmod(index - offset, 12)
        real = (await compute_budget(month=m + 1, year=y, account_id=None, db=db))["depenses_reelles"]
        if real > 0:
            expenses.append(real)

    liquid = (await compute_budget(month=month, year=year, account_id=None, db=db))["epargne_total"]
    average = sum(expenses) / len(expenses) if expenses else 0.0
    return {
        "months": round(liquid / average, 1) if average > 0 else None,
        "liquid_savings": round(liquid, 2),
        "avg_monthly_real_expenses": round(average, 2),
        "months_used": len(expenses),
    }
