"""Répartition des dépenses par catégorie et top marchands du mois."""
from types import SimpleNamespace
from typing import Any

from sqlalchemy.orm import Session

from app.core.i18n import tr
from app.repositories.analytics import budget as budget_repo
from app.repositories.analytics import metrics as repo
from app.repositories.analytics.common import ticket_restaurant_account_ids
from app.services.budget.budget_period import period_bounds
from app.services.comptes.exchange_rates import flow_rates


def uncategorized() -> SimpleNamespace:
    """Bloc des dépenses sans catégorie, nommé dans la langue de la requête."""
    return SimpleNamespace(
        id=None, name=tr("reports.uncategorized"), icon=None, color="#94a3b8", monthly_limit=None, annual_limit=None, category_group=None, role=None
    )


async def compute_expenses_by_category(db: Session, month: int, year: int, account_id: int | None = None) -> dict[str, Any]:
    start, end = period_bounds(db, year, month)
    fx = await flow_rates(db, start, end, account_id)
    tr_accounts = set() if account_id else ticket_restaurant_account_ids(db)

    # Agrégat par catégorie après conversion ; les dépenses sans catégorie forment un bloc à part
    category_totals: dict[int | None, dict[str, Any]] = {}
    for row in repo.category_expense_rows(db, start, end, account_id, tr_accounts):
        category = row.Category or uncategorized()
        if category.id not in category_totals:
            category_totals[category.id] = {"category": category, "total": 0.0}
        category_totals[category.id]["total"] += fx.convert(row.total, row.currency, row.day)
    total_amount = sum(item["total"] for item in category_totals.values())

    # Versements : comptés dans la catégorie de rôle « investissement »
    itx_rows = budget_repo.budget_versements_by_currency(db, start, end, account_id)
    if itx_rows:
        inv_cat = budget_repo.investment_category(db)
        if inv_cat:
            if inv_cat.id not in category_totals:
                category_totals[inv_cat.id] = {"category": inv_cat, "total": 0.0}
            for row in itx_rows:
                category_totals[inv_cat.id]["total"] += fx.convert(row.total, row.currency, row.day)
            total_amount = sum(item["total"] for item in category_totals.values())

    return {
        "month": month,
        "year": year,
        "base_currency": fx.currency,
        "total": round(total_amount, 2),
        "items": [_category_item(item, total_amount)
                  for item in sorted(category_totals.values(), key=lambda x: x["total"], reverse=True)],
    }


def category_ref(cat: Any) -> dict[str, Any]:
    return {
        "id": cat.id,
        "name": cat.name,
        "role": cat.role,
        "icon": cat.icon,
        "color": cat.color,
        "monthly_limit": cat.monthly_limit,
        "annual_limit": cat.annual_limit,
    }


def _category_item(item: dict[str, Any], total_amount: float) -> dict[str, Any]:
    amount = item["total"]
    pct = (amount / total_amount * 100.0) if total_amount > 0 else 0.0
    return {
        "category": category_ref(item["category"]),
        "total": round(amount, 2),
        "percentage": round(pct, 2),
    }


async def compute_top_merchants(db: Session, month: int, year: int, limit: int = 5,
                                account_id: int | None = None) -> dict[str, Any]:
    start, end = period_bounds(db, year, month)
    fx = await flow_rates(db, start, end, account_id)
    tr_accounts = set() if account_id else ticket_restaurant_account_ids(db)

    merchant_totals: dict[str, Any] = {}
    for row in repo.merchant_expense_rows(db, start, end, account_id, tr_accounts):
        if row.merchant not in merchant_totals:
            merchant_totals[row.merchant] = 0.0
        merchant_totals[row.merchant] += fx.convert(row.total, row.currency, row.day)

    sorted_merchants = sorted(merchant_totals.items(), key=lambda x: x[1], reverse=True)[:limit]
    items = [{"merchant": name, "total": round(float(total), 2)} for name, total in sorted_merchants]
    return {"month": month, "year": year, "base_currency": fx.currency, "items": items}
