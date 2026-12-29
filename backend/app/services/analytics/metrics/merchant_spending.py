"""Dépenses de chaque marchand, mois par mois et année par année, avec recherche (Bilan › Dépenses › Marchands)."""
from types import SimpleNamespace
from typing import Any

from sqlalchemy.orm import Session

from app.core.time import end_of_today
from app.domain.budget_period import period_key
from app.domain.category_spending import default_year, spending_table
from app.domain.merchant_spending import Purchase, is_subscription, purchase_summary, search_purchases
from app.domain.subscriptions import resolve_kind
from app.repositories.analytics import spending as repo
from app.repositories.analytics.common import ticket_restaurant_account_ids
from app.services.budget.budget_period import current_period, periods_in_use
from app.services.comptes.exchange_rates import flow_rates


async def compute_merchant_spending(db: Session, year: int | None = None, search: str = "", subscriptions: bool = True) -> dict[str, Any]:
    """Mêmes dépenses réelles que le budget. `subscriptions=False` écarte les paiements d'abonnement, un par un : les
    autres achats du même marchand restent. `search` restreint tout, totaux compris, aux marchands trouvés."""
    current = current_period(db)
    end = end_of_today()
    periods = periods_in_use(db)
    fx = await flow_rates(db, None, end)
    kinds = {r.id: resolve_kind(r.kind, r.role, r.type, bool(r.transfer_to_account_id))[0] for r in repo.recurring_kind_rows(db)}

    purchases: list[Purchase] = []
    looks: dict[str, SimpleNamespace] = {}  # du plus ancien au plus récent : la dernière opération donne l'icône
    for row in repo.merchant_purchase_rows(db, end, ticket_restaurant_account_ids(db)):
        purchases.append(Purchase(
            row.merchant, (row.merchant, row.label, row.original_merchant or ""), row.day,
            fx.convert(row.total, row.currency, row.day), is_subscription(row.recurring_transaction_id, row.role, kinds)))
        looks[row.merchant] = SimpleNamespace(
            id=row.merchant, name=row.merchant, icon=row.icon or row.category_icon, color=row.color or row.category_color)

    month_of = {day: period_key(periods, day) for day in {p.day for p in purchases}}
    since = min(month_of.values(), default=None)
    shown_year = year or default_year(((None, key) for key in month_of.values()), current)
    if search.strip():
        purchases = search_purchases(purchases, search)
    kept = purchases if subscriptions else [p for p in purchases if not p.subscription]
    hidden = 0.0 if subscriptions else sum(
        p.amount for p in purchases if p.subscription and month_of[p.day].startswith(f"{shown_year:04d}-"))

    amounts: dict[tuple[str | None, str], float] = {}
    for p in kept:
        key = (p.merchant, month_of[p.day])
        amounts[key] = amounts.get(key, 0.0) + p.amount
    merchants = [looks[name] for name in {p.merchant for p in kept}]
    table = spending_table(amounts, merchants, None, shown_year, current, since)
    items = []
    for item in table["items"]:
        look = item.pop("category")
        items.append({**item, "merchant": look.name, "icon": look.icon, "color": look.color})
    return {**table, "base_currency": fx.currency, "items": items, "summary": purchase_summary(kept),
            "hidden_subscriptions": round(hidden, 2)}
