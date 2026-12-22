"""Série annuelle : flux mensuels, points de solde (vue compte) et salaires."""
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.core.time import end_of_today, now_local
from app.domain.budget import elapsed_days
from app.domain.currency import FlowRates
from app.repositories.analytics import metrics as repo
from app.repositories.analytics.common import ticket_restaurant_account_ids
from app.services.budget.budget_period import period_bounds
from app.services.comptes.exchange_rates import flow_rates


async def compute_timeseries(db: Session, year: int, account_id: int | None = None) -> dict[str, Any]:
    now = now_local()
    fx = await flow_rates(db, period_bounds(db, year, 1)[0], period_bounds(db, year, 12)[1], account_id)
    if not repo.has_activity_in_year(db, year, account_id):
        # Aucune donnée sur l'année : séries vides plutôt que douze zéros
        return {"year": year, "account_id": account_id, "base_currency": fx.currency, "monthly_flows": [], "balance_points": [],
                "salary_series": []}

    tr_accounts = ticket_restaurant_account_ids(db)
    monthly = []
    for month in range(1, 13):
        start, end = period_bounds(db, year, month)
        if start > now:  # mois à venir
            continue
        income, expense = _month_flows(db, start, end, account_id, tr_accounts, fx)
        # Mois retenu s'il a des flux, ou s'il est en cours
        if income > 0 or expense > 0 or start <= now < end:
            days = elapsed_days(start, end, now)
            monthly.append({
                "month": month,
                "income": round(float(income), 2),
                "expense": round(float(expense), 2),
                "burn_rate": round(float(expense) / max(days, 1), 2),
            })

    # Vue globale : des soldes de comptes entremêlés n'ont pas de sens, pas de points
    balance_points = [
        {"date": tx.date.isoformat(), "running_balance": round(float(tx.running_balance), 2), "account_id": tx.account_id}
        for tx in repo.account_transactions(db, account_id, before=end_of_today())
    ] if account_id is not None else []

    return {
        "year": year,
        "account_id": account_id,
        "base_currency": fx.currency,
        "monthly_flows": monthly,
        "balance_points": balance_points,
        "salary_series": _salary_series(db, year, account_id, fx, now),
    }


def _month_flows(db: Session, start: datetime, end: datetime, account_id: int | None, tr_accounts: set[int],
                 fx: FlowRates) -> tuple[float, float]:
    """Revenus (dividendes compris) et dépenses du mois, comme le budget : versements et retraits en vue compte."""
    income = fx.total(repo.month_income_rows(db, start, end, account_id, tr_accounts))
    income += fx.total(repo.month_investment_rows(db, start, end, "dividende", account_id))
    expense = fx.total(repo.month_expense_rows(db, start, end, account_id, tr_accounts))
    if account_id:
        income += fx.total(repo.month_investment_rows(db, start, end, "versement", account_id))
        expense += fx.total(repo.month_investment_rows(db, start, end, "retrait", account_id))
    return income, expense


def _salary_series(db: Session, year: int, account_id: int | None, fx: FlowRates, now: datetime) -> list[dict[str, Any]]:
    salary_by_month: dict[int, float] = {}
    for month in range(1, 13):
        m_start, m_end = period_bounds(db, year, month)
        total = fx.total(repo.salary_rows(db, m_start, m_end, account_id))
        if total:
            salary_by_month[month] = total
    return [
        {"month": month, "salary": salary_by_month.get(month, 0.0)}
        for month in range(1, 13)
        # Mois passés ou en cours ayant un salaire
        if period_bounds(db, year, month)[0] <= now and (salary_by_month.get(month, 0) > 0)
    ]
