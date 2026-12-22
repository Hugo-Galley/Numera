"""Historique mensuel des KPI (sparklines) : revenus, dépenses, investissements, épargne."""
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session

from app.core.time import now_local
from app.domain.currency import rate_on, to_eur
from app.domain.metrics import kpi_row, savings_at
from app.integrations.currency import get_exchange_rates
from app.models.investment_transaction import InvestmentTransaction
from app.models.transaction import Transaction
from app.repositories.analytics import metrics as repo
from app.repositories.analytics.common import savings_account_ids, savings_events_by_account, ticket_restaurant_account_ids
from app.services.budget.budget_period import current_period, months_back, period_bounds, period_key_expr
from app.services.comptes.exchange_rates import preload_historical_rates


def _add(totals: dict[str, float], key: str, amount: float) -> None:
    totals[key] = totals.get(key, 0.0) + amount


async def compute_kpi_history(db: Session, months_count: int = 6, account_id: int | None = None) -> list[dict[str, Any]]:
    now = now_local()
    if account_id:  # compte demandé, y compris celui d'un tiers
        account = repo.get_account(db, account_id)
        savings_ids = [account_id] if account and account.type == "epargne" and account.active else []
    else:
        savings_ids = savings_account_ids(db)
    savings_accounts = repo.accounts_by_ids(db, savings_ids)
    rates = await get_exchange_rates("EUR")
    tr_accounts = ticket_restaurant_account_ids(db)

    # Pas de transaction : aucun mois à afficher
    if not repo.earliest_transaction_date(db, account_id):
        return []

    history_months = months_back(db, months_count)
    current_ym = current_period(db)
    overall_start = period_bounds(db, *history_months[0])[0]
    overall_end = period_bounds(db, *history_months[-1])[1]
    month_rates = await _month_rates(db, history_months, current_ym, rates)
    maps = _monthly_maps(db, overall_start, overall_end, account_id, tr_accounts, rates, month_rates)
    all_savings_events = savings_events_by_account(db, savings_ids, overall_end) if savings_ids else {}

    results = []
    for y, m in history_months:
        start, end = period_bounds(db, y, m)
        if start > now:  # mois à venir
            continue
        key = f"{y:04d}-{m:02d}"
        rev, dep = maps["rev"].get(key, 0.0), maps["dep"].get(key, 0.0)
        # Ni revenu ni dépense, hors mois en cours : on resserre le graphique
        if rev == 0 and dep == 0 and (y, m) != current_ym:
            continue
        results.append(kpi_row(
            y, m, rev=rev, inte=maps["inte"].get(key, 0.0), dep=dep, inv=maps["inv"].get(key, 0.0),
            cat_inv=maps["cat_inv"].get(key, 0.0),
            epargne=savings_at(all_savings_events, end, savings_accounts, month_rates.get(key, rates)),
            account_view=bool(account_id),
        ))
    return results


async def _month_rates(db: Session, months: list[tuple[int, int]], current_ym: tuple[int, int],
                       rates: dict[str, float]) -> dict[str, dict[str, float]]:
    """Taux de chaque mois passé, au dernier jour du mois budgétaire (taux datés, une série par devise) ; le mois en
    cours, ou une devise sans taux daté connu, garde les taux du jour."""
    currencies = repo.account_currencies(db) - {"EUR"}
    bounds = {f"{y:04d}-{m:02d}": period_bounds(db, y, m) for y, m in months if (y, m) != current_ym}
    bounds = {key: b for key, b in bounds.items() if b[1] <= now_local()}
    if not currencies or not bounds:
        return {}
    first = min(b[0] for b in bounds.values()).date()
    last = max(b[1] for b in bounds.values()).date()
    series = {c: await preload_historical_rates(db, c, first, last) for c in sorted(currencies)}
    result: dict[str, dict[str, float]] = {}
    for key, (_start, end) in bounds.items():
        day = (end - timedelta(days=1)).date()
        dated = {c: rate for c in currencies if (rate := rate_on(series[c], day))}
        result[key] = {**rates, **dated}
    return result


def _monthly_maps(db: Session, start: datetime, end: datetime, account_id: int | None, tr_accounts: set[int],
                  rates: dict[str, Any], month_rates: dict[str, dict[str, float]]) -> dict[str, dict[str, float]]:
    """Totaux EUR par mois budgétaire : revenus, intérêts, dépenses, investissements, sorties catégorisées investies.

    Chaque mois passé est converti à ses taux (`month_rates`), le mois en cours aux taux du jour."""

    def eur(row: Any) -> float:
        return to_eur(row.total, row.currency, month_rates.get(row.m_label, rates))

    maps: dict[str, dict[str, float]] = {name: {} for name in ("rev", "dep", "inte", "inv", "cat_inv")}
    tx_label = period_key_expr(db, Transaction.date, start, end).label("m_label")

    for row in repo.kpi_transaction_rows(db, tx_label, start, end, account_id, tr_accounts):
        amount_eur = eur(row)
        if row.type in ("Entree", "Interets"):
            _add(maps["rev"], row.m_label, amount_eur)
        if row.type == "Interets":
            _add(maps["inte"], row.m_label, amount_eur)
        if row.type == "Sortie":
            _add(maps["dep"], row.m_label, amount_eur)

    itx_label = period_key_expr(db, InvestmentTransaction.date, start, end).label("m_label")
    for row in repo.kpi_investment_rows(db, itx_label, start, end, account_id):
        amount_eur = eur(row)
        if row.type == "dividende":
            _add(maps["rev"], row.m_label, amount_eur)
            _add(maps["inte"], row.m_label, amount_eur)
        elif row.type == "versement":
            _add(maps["inv"], row.m_label, amount_eur)

    for row in repo.kpi_categorized_investment_rows(db, tx_label, start, end, account_id, tr_accounts):
        amount_eur = eur(row)
        _add(maps["inv"], row.m_label, amount_eur)
        _add(maps["cat_inv"], row.m_label, amount_eur)

    for row in repo.kpi_category_interest_rows(db, tx_label, start, end, account_id, tr_accounts):
        _add(maps["inte"], row.m_label, eur(row))
    return maps
