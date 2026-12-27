"""Budget du mois : flux (revenus, intérêts, dépenses, investissements), taux d'épargne et patrimoine.

Vue globale : flux convertis en EUR, patrimoine par le calculateur unique `account_values`.
Vue compte (`account_id`) : flux et soldes dans la devise du compte.
"""
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleError, DomainError, InternalError, NotFoundError
from app.core.i18n import tr
from app.core.logging import get_logger
from app.core.time import end_of_today, now_local
from app.domain.budget import elapsed_days, savings_rate
from app.domain.category_roles import SAVINGS_ROLES
from app.domain.currency import FlowRates, convert
from app.integrations.currency import get_exchange_rates
from app.models.account import Account
from app.repositories.analytics import budget as repo
from app.repositories.analytics.common import savings_events_by_account, ticket_restaurant_account_ids
from app.repositories.comptes import accounts as accounts_repo
from app.repositories.comptes import balances
from app.repositories.comptes.balances import active_accounts
from app.services.budget.budget_period import period_bounds
from app.services.comptes.exchange_rates import flow_rates
from app.services.comptes.wealth import account_values
from app.services.investissement.portfolio import positions_values_eur

logger = get_logger(__name__)

INVESTMENT_ACCOUNT_TYPES = ("investissement", "assurance_vie")


@dataclass
class _Flows:
    revenus: float
    interets: float
    depenses: float
    real_depenses: float
    investments: float
    remaining: float
    set_aside: float
    savings_rate: float
    burn_rate: float = 0.0


@dataclass
class _Wealth:
    checking: float = 0.0
    savings: float = 0.0
    investments: float = 0.0
    other: float = 0.0
    solde_actuel: float = 0.0


async def compute_budget(db: Session, month: int | None = None, year: int | None = None,
                         account_id: int | None = None) -> dict[str, Any]:
    if account_id is not None and accounts_repo.get(db, account_id) is None:
        raise NotFoundError(tr("errors.account_not_found"))
    if bool(month) != bool(year):
        raise BusinessRuleError(tr("errors.month_year_together"))
    try:
        start = None
        end = end_of_today()
        rates = await get_exchange_rates("EUR")
        if month and year:
            start, end = period_bounds(db, year, month)
        days = _days(db, start, end, bool(month and year))
        is_current_period = end >= end_of_today()
        if account_id:
            account = accounts_repo.get(db, account_id)
            if not account:
                raise NotFoundError(tr("errors.account_not_found"))
            wealth = await _account_wealth(db, account, end, rates, is_current_period)
            flows = _account_flows(db, account, start, end, days)
        else:
            account = None
            flows = _global_flows(db, start, end, await flow_rates(db, start, end), days)
            wealth = await _global_wealth(db, end, is_current_period)
        return _response(month, year, flows, wealth, account)
    except DomainError:
        raise
    except Exception:
        # Détail volontairement absent de la réponse : il reste dans les logs
        logger.exception("Erreur dans budget_analytics")
        raise InternalError(tr("errors.budget_internal")) from None


def _days(db: Session, start: datetime | None, end: datetime, monthly: bool) -> int:
    """Jours servant au burn rate : écoulés dans le mois, sinon depuis la première transaction."""
    if monthly and start is not None:
        return elapsed_days(start, end, now_local())
    earliest = repo.earliest_transaction_date(db)
    return max((now_local() - earliest).days, 1) if earliest else 1


def _global_flows(db: Session, start: datetime | None, end: datetime, fx: FlowRates, days: int) -> _Flows:
    """Flux de la vue globale en EUR, au taux de leur jour (courant/épargne hors tickets restaurant, dividendes)."""
    tr_accounts = ticket_restaurant_account_ids(db)
    dividends = fx.total(repo.dividends_by_currency(db, start, end))
    revenus = fx.total(repo.income_by_currency(db, start, end, tr_accounts)) + dividends
    interets = fx.total(repo.interests_by_currency(db, start, end, tr_accounts)) + dividends
    depenses = fx.total(repo.expenses_by_currency(db, start, end, tr_accounts))
    # Les dépenses ne contiennent que les sorties catégorisées : on ne retranche
    # que celles-ci, jamais les versements (absents de `depenses`).
    categorized = fx.total(repo.categorized_investments_by_currency(db, start, end, tr_accounts))
    investments = categorized + fx.total(repo.budget_versements_by_currency(db, start, end))
    real_depenses = depenses - categorized
    # Mis de côté : l'investi du mois + les virements nets du courant vers l'épargne (Livret A, assurance-vie…)
    transfers = repo.savings_transfers(db, start, end)
    set_aside = (investments + fx.total(row for row in transfers if row.type == "Entree")
                 - fx.total(row for row in transfers if row.type == "Sortie"))
    return _Flows(
        revenus=revenus, interets=interets, depenses=depenses, real_depenses=real_depenses,
        investments=investments, remaining=revenus - depenses, set_aside=set_aside,
        savings_rate=savings_rate(revenus, real_depenses), burn_rate=real_depenses / max(days, 1),
    )


def _account_flows(db: Session, account: Account, start: datetime | None, end: datetime, days: int) -> _Flows:
    """Flux d'un compte dans sa devise ; un versement ou un dividende est une entrée, un retrait une dépense."""
    account_id = account.id
    revenus = repo.account_transactions_sum(db, account_id, start, end, ["Entree", "Interets"])
    dividends = repo.account_investment_sum(db, account_id, start, end, "dividende")
    revenus += repo.account_investment_sum(db, account_id, start, end, "versement") + dividends
    depenses = repo.account_transactions_sum(db, account_id, start, end, ["Sortie"])
    depenses += repo.account_investment_sum(db, account_id, start, end, "retrait")
    investments = repo.account_transactions_sum(db, account_id, start, end, ["Sortie"], roles=SAVINGS_ROLES)
    investments += repo.account_investment_sum(db, account_id, start, end, "versement")
    # Compte titres : un versement est une entrée du compte, pas une dépense à retrancher
    real_depenses = depenses if account.type in INVESTMENT_ACCOUNT_TYPES else depenses - investments
    return _Flows(
        revenus=revenus,
        interets=repo.account_interest_sum(db, account_id, start, end) + dividends,
        depenses=depenses, real_depenses=real_depenses, investments=investments, remaining=revenus - depenses,
        set_aside=investments,
        # Mêmes formules que la vue globale : taux plafonné, burn rate sur les jours écoulés
        savings_rate=savings_rate(revenus, real_depenses), burn_rate=max(real_depenses, 0.0) / max(days, 1),
    )


async def _global_wealth(db: Session, end: datetime, is_current_period: bool) -> _Wealth:
    """Patrimoine de tous les comptes actifs, tous types, par le calculateur unique."""
    accounts = active_accounts(db)
    # Période en cours : valeur actuelle (positions × cours) ; mois passé : valeur à sa date
    values = await account_values(db, accounts, end if not is_current_period else None)
    account_by_id = {a.id: a for a in accounts}
    wealth = _Wealth(
        investments=sum(v.value_eur for i, v in values.items() if account_by_id[i].type in INVESTMENT_ACCOUNT_TYPES),
        checking=sum(v.value_eur for i, v in values.items() if account_by_id[i].type == "courant"),
        savings=sum(v.value_eur for i, v in values.items() if account_by_id[i].type == "epargne"),
        other=sum(
            v.value_eur
            for i, v in values.items()
            if account_by_id[i].type not in ("courant", "epargne", *INVESTMENT_ACCOUNT_TYPES)
        ),
    )
    wealth.solde_actuel = wealth.checking + wealth.savings + wealth.investments + wealth.other
    return wealth


async def _account_wealth(db: Session, account: Account, end: datetime, rates: dict[str, Any],
                          is_current_period: bool) -> _Wealth:
    """Valeur d'un compte dans sa devise : titres, solde courant ou épargne selon son type."""
    wealth = _Wealth(investments=await _account_investment_value(db, account, end, rates, is_current_period))
    for row in repo.latest_balance_rows(db, account.id, end):
        if row.type == "courant":
            wealth.checking += row.total
    # Épargne : valeur tenant compte des relevés, pas seulement des transactions
    if account.type == "epargne" and account.active:
        for items in savings_events_by_account(db, [account.id], end).values():
            if items:
                wealth.savings += items[-1][2]
    if account.type in INVESTMENT_ACCOUNT_TYPES:
        wealth.solde_actuel = wealth.investments
    elif account.type == "epargne":
        wealth.solde_actuel = wealth.savings
    else:
        wealth.solde_actuel = wealth.checking
    return wealth


async def _account_investment_value(db: Session, account: Account, end: datetime, rates: dict[str, float],
                                    is_current_period: bool) -> float:
    """Compte titres : positions × cours (période en cours), sinon dernier relevé, sinon dernier solde."""
    positions_values = await positions_values_eur(db, [account]) if is_current_period else {}
    if account.type not in INVESTMENT_ACCOUNT_TYPES:
        return 0.0
    if account.id in positions_values:
        return convert(positions_values[account.id][0], "EUR", account.currency, rates)
    snapshot = balances.latest_snapshot(db, account.id, before=end)
    if snapshot:
        return float(snapshot.current_value)
    last_tx = balances.latest_transaction(db, account.id, before=end)
    return float(last_tx.running_balance) if last_tx else 0.0


def _response(month: int | None, year: int | None, flows: _Flows, wealth: _Wealth, account: Account | None) -> dict[str, Any]:
    saved = flows.remaining if account else flows.revenus - flows.real_depenses
    return {
        "month": month,
        "year": year,
        "base_currency": account.currency if account else "EUR",
        "revenus_totaux": round(float(flows.revenus), 2),
        "interets_totaux": round(float(flows.interets), 2),
        "depenses_totales": round(float(flows.depenses), 2),
        "depenses_reelles": round(float(flows.real_depenses), 2),
        "investissements_du_mois": round(float(flows.investments), 2),
        "revenus_apres_depenses": round(float(flows.remaining), 2),
        # Vue globale : épargné = revenus − dépenses réelles (numérateur du taux d'épargne), dont
        # `reste_tresorerie` = ce qui reste une fois tous les investissements du mois sortis
        "epargne_realisee": round(float(saved), 2),
        # Deux notions distinctes, à ne pas afficher sous le même nom :
        # `solde_du_mois` = revenus − dépenses réelles (= `epargne_realisee`, numérateur du taux d'épargne) ;
        # `mis_de_cote` = argent envoyé vers l'épargne et les placements (investi du mois + virements nets vers l'épargne).
        "solde_du_mois": round(float(saved), 2),
        "mis_de_cote": round(float(flows.set_aside), 2),
        "reste_tresorerie": round(float(saved - (0.0 if account else flows.investments)), 2),
        "taux_epargne": round(float(flows.savings_rate), 2),
        "burn_rate": round(float(flows.burn_rate), 2),
        "patrimoine_net_total": round(float(wealth.checking + wealth.savings + wealth.investments + wealth.other), 2),
        "epargne_total": round(float(wealth.savings), 2),
        "solde_actuel": round(float(wealth.solde_actuel), 2),
    }
