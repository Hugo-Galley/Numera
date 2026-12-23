"""Historique mensuel des KPI (sparklines) : revenus, dépenses, investissements, épargne."""
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy.orm import Session

from app.core.time import now_local
from app.domain.currency import FlowRates, rate_on
from app.domain.metrics import kpi_row, savings_at
from app.integrations.currency import get_exchange_rates
from app.models.account import Account
from app.models.investment_transaction import InvestmentTransaction
from app.models.transaction import Transaction
from app.repositories.analytics import metrics as repo
from app.repositories.analytics.common import savings_account_ids, savings_events_by_account, ticket_restaurant_account_ids
from app.services.budget.budget_period import current_period, months_back, period_bounds, period_key_expr
from app.services.comptes.exchange_rates import flow_rates, preload_historical_rates
from app.services.comptes.wealth import INVESTMENT_TYPES


async def compute_kpi_history(db: Session, months_count: int = 6, account_id: int | None = None) -> list[dict[str, Any]]:
    now = now_local()
    account = repo.get_account(db, account_id) if account_id else None
    if account_id:  # compte demandé, y compris celui d'un tiers
        savings_ids = [account_id] if account and account.type == "epargne" and account.active else []
    else:
        savings_ids = savings_account_ids(db)
    savings_accounts = repo.accounts_by_ids(db, savings_ids)
    rates = await get_exchange_rates("EUR")
    tr_accounts = ticket_restaurant_account_ids(db)

    # Aucune opération : aucun mois à afficher
    if not repo.has_activity(db, account_id):
        return []

    history_months = months_back(db, months_count)
    current_ym = current_period(db)
    overall_start = period_bounds(db, *history_months[0])[0]
    overall_end = period_bounds(db, *history_months[-1])[1]
    month_rates = await _month_rates(db, history_months, current_ym, rates)
    fx = await flow_rates(db, overall_start, overall_end, account_id)
    maps = _monthly_maps(db, overall_start, overall_end, account, tr_accounts, fx)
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
            epargne=savings_at(all_savings_events, end, savings_accounts, month_rates.get(key, rates), fx.currency),
            currency=fx.currency,
        ))
    return results


async def _month_rates(db: Session, months: list[tuple[int, int]], current_ym: tuple[int, int],
                       rates: dict[str, float]) -> dict[str, dict[str, float]]:
    """Taux de valorisation de l'épargne à la fin de chaque mois passé, au dernier jour du mois budgétaire (taux datés, une série par devise) ; le mois en
    cours, ou une devise sans taux daté connu, garde les taux du jour."""
    currencies = repo.account_currencies(db) - {"EUR"}
    bounds = {f"{y:04d}-{m:02d}": period_bounds(db, y, m) for y, m in months if (y, m) != current_ym}
    bounds = {key: b for key, b in bounds.items() if b[1] <= now_local()}
    if not currencies or not bounds:
        return {}
    first = min(b[0] for b in bounds.values()).date()
    last = max(b[1] for b in bounds.values()).date()
    series = {c: await preload_historical_rates(db, c, first, last, persist=False) for c in sorted(currencies)}
    result: dict[str, dict[str, float]] = {}
    for key, (_start, end) in bounds.items():
        day = (end - timedelta(days=1)).date()
        dated = {c: rate for c in currencies if (rate := rate_on(series[c], day))}
        result[key] = {**rates, **dated}
    return result


def _monthly_maps(db: Session, start: datetime, end: datetime, account: Account | None,
                  tr_accounts: set[int], fx: FlowRates) -> dict[str, dict[str, float]]:
    """Totaux par mois budgétaire : revenus, intérêts, dépenses, investissements, sorties catégorisées investies.

    Mêmes règles que le budget : euros au taux du jour de chaque flux, ou devise du compte demandé (versements et
    dividendes y sont des entrées, retraits des sorties)."""
    account_id = account.id if account else None
    maps: dict[str, dict[str, float]] = {name: {} for name in ("rev", "dep", "inte", "inv", "cat_inv")}

    def spread(rows: list[Any], names: Callable[[Any], tuple[str, ...]]) -> None:
        for row in rows:
            for name in names(row):
                maps[name][row.m_label] = maps[name].get(row.m_label, 0.0) + fx.convert(row.total, row.currency, row.day)

    # Séries alimentées par chaque type ; en vue compte, un versement est aussi une entrée du compte
    by_type = {"Entree": ("rev",), "Interets": ("rev", "inte"), "Sortie": ("dep",), "dividende": ("rev", "inte"),
               "retrait": ("dep",), "versement": ("rev", "inv", "cat_inv") if account else ("inv",)}
    tx_label = period_key_expr(db, Transaction.date, start, end).label("m_label")
    itx_label = period_key_expr(db, InvestmentTransaction.date, start, end).label("m_label")
    spread(repo.kpi_transaction_rows(db, tx_label, start, end, account_id, tr_accounts), lambda row: by_type.get(row.type, ()))
    spread(repo.kpi_investment_rows(db, itx_label, start, end, account_id), lambda row: by_type[row.type])
    spread(repo.kpi_categorized_investment_rows(db, tx_label, start, end, account_id, tr_accounts), lambda _: ("inv", "cat_inv"))
    spread(repo.kpi_category_interest_rows(db, tx_label, start, end, account_id, tr_accounts), lambda _: ("inte",))
    if account and account.type in INVESTMENT_TYPES:
        maps["cat_inv"] = {}  # compte de placement : rien à retrancher de ses dépenses, comme dans son budget
    return maps
