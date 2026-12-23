"""Dividende d'une position partagée avec un tiers : seule ma part entre dans les flux personnels (budget, historique, Sankey…)."""
from datetime import timedelta

import pytest

from app.domain.holdings import owned_share
from app.models.investment_transaction import InvestmentTransaction
from app.models.portfolio_holding import PortfolioHolding
from app.repositories.analytics.common import own_investment_amount
from tests.clock import FROZEN_NOW
from tests.comptes.test_third_party_holdings import _give, _shared_account, offline_market  # noqa: F401 (fixture)

pytestmark = pytest.mark.usefixtures("frozen_clock")
MONTH = {"month": FROZEN_NOW.month, "year": FROZEN_NOW.year}


def _get(client, path, **params):
    response = client.get(path, params=params)
    assert response.status_code == 200, response.text
    return response.json()


def _add(client, account_id, amount, ticker):
    response = client.post("/investment-transactions", json={
        "account_id": account_id, "date": (FROZEN_NOW - timedelta(days=2)).isoformat(), "type": "dividende", "amount": amount, "ticker": ticker})
    assert response.status_code == 201, response.text


@pytest.fixture
def shared(client, db_session):
    """BNP : 40 parts dont 10 à Maman (100 reçus) ; AXA : tout à Maman (50) ; un titre déjà revendu (8)."""
    account_id = _shared_account(client, db_session)
    _give(client, db_session, account_id, "BNP.PA", quantity=10)
    _give(client, db_session, account_id, "CS.PA")
    _add(client, account_id, 100, "bnp.pa")
    _add(client, account_id, 50, "CS.PA")
    _add(client, account_id, 8, "MSFT")
    return account_id


def _flows(client, **scope):
    """Revenus lus sur chaque route de flux."""
    sankey = _get(client, "/analytics/sankey", **MONTH, **scope)
    dividends = [n["name"] for n in sankey["nodes"]].index("Dividendes")
    history = _get(client, "/analytics/kpi-history", months=1, **scope)
    return {
        "budget": _get(client, "/analytics/budget", **MONTH, **scope)["revenus_totaux"],
        "interets": _get(client, "/analytics/budget", **MONTH, **scope)["interets_totaux"],
        "kpi": (history["items"] if isinstance(history, dict) else history)[-1]["revenus"],
        "sankey": sum(link["value"] for link in sankey["links"] if link["source"] == dividends),
    }


def test_global_flows_count_only_my_share(client, shared):
    # 75 % de 100, rien des 50 de Maman, les 8 du titre revendu en entier
    assert _flows(client) == dict.fromkeys(("budget", "interets", "kpi", "sankey"), 83)
    assert _get(client, "/analytics/money-flow", **MONTH)["income"] == 83
    assert _get(client, "/analytics/monthly-report", **MONTH)["income"] == 83
    assert _get(client, "/analytics/wrapped", year=MONTH["year"])["totals"]["dividends"] == 83


def test_account_view_keeps_the_whole_dividend(client, shared):
    """La vue du compte montre ce qu'il a reçu, comme sa page."""
    assert _flows(client, account_id=shared) == dict.fromkeys(("budget", "interets", "kpi", "sankey"), 158)


@pytest.mark.parametrize(("quantity", "held_for", "held_for_quantity"), [
    (40, None, None), (40, "Maman", None), (40, "Maman", 10), (40, "Maman", 50), (0, "Maman", 10), (40, None, 10), (40, "", 10),
])
def test_sql_share_is_the_domain_share(client, db_session, quantity, held_for, held_for_quantity):
    account_id = _shared_account(client, db_session)
    _add(client, account_id, 100, "BNP.PA")  # avant la position : l'écriture la recalcule
    holding = db_session.query(PortfolioHolding).filter_by(account_id=account_id, ticker="BNP.PA").one()
    holding.quantity, holding.held_for, holding.held_for_quantity = quantity, held_for, held_for_quantity
    db_session.commit()

    amount = db_session.query(own_investment_amount()).filter(InvestmentTransaction.type == "dividende").scalar()
    assert amount == pytest.approx(100 * owned_share(quantity, held_for, held_for_quantity))
