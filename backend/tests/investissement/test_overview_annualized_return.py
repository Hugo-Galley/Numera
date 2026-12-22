"""Rendement annualisé de la synthèse : même durée minimale qu'un compte seul, comptes à performance non fiable écartés."""
from datetime import date, timedelta

import pytest

import app.services.investissement.market.quotes as market_quotes
from app.domain.portfolio import annualized_return
from app.integrations import yahoo_finance
from app.repositories.investissement import security_prices
from tests.clock import FROZEN_NOW

pytestmark = pytest.mark.usefixtures("frozen_clock")

TODAY = FROZEN_NOW.date()


@pytest.fixture(autouse=True)
def offline_market(monkeypatch):
    async def no_chart(client, sym, params):
        return None

    monkeypatch.setattr(yahoo_finance, "fetch_chart", no_chart)
    market_quotes._QUOTES_CACHE.clear()
    yield
    market_quotes._QUOTES_CACHE.clear()


def _iso(days_ago: int) -> str:
    return (FROZEN_NOW - timedelta(days=days_ago)).isoformat()


def _account(client, name):
    resp = client.post("/accounts", json={"name": name, "type": "investissement", "currency": "EUR"})
    assert resp.status_code in (200, 201), resp.text
    return resp.json()["id"]


def _operation(client, account_id, days_ago, tx_type, amount, **extra):
    resp = client.post("/investment-transactions", json={
        "account_id": account_id, "date": _iso(days_ago), "type": tx_type, "amount": amount, **extra})
    assert resp.status_code == 201, resp.text


def _prices(db, ticker, *points):
    for days_ago, close in points:
        security_prices.store_price(db, ticker, (FROZEN_NOW - timedelta(days=days_ago)).date(), close, "EUR")
    db.commit()


def _get(client, path):
    resp = client.get(path)
    assert resp.status_code == 200, resp.text
    return resp.json()


def _bought(client, db, days_ago, *, name="CTO", ticker="CS.PA"):
    """1000 € versés et investis il y a `days_ago` jours, qui valent 1050 € aujourd'hui."""
    account_id = _account(client, name)
    _operation(client, account_id, days_ago, "versement", 1000)
    _operation(client, account_id, days_ago, "achat", 1000, ticker=ticker, quantity=10, unit_price=100)
    _prices(db, ticker, (days_ago, 100), (0, 105))
    return account_id


def _unreliable(client, db):
    """10 000 € versés avant un inventaire de 1000 €, sans relevé : performance du compte masquée."""
    account_id = _account(client, "Ancien CTO")
    _operation(client, account_id, 300, "versement", 10000)
    resp = client.post("/holdings/baseline", json={
        "account_id": account_id, "date": _iso(200),
        "holdings": [{"ticker": "CW8.PA", "asset_name": "MSCI World", "quantity": 10, "buy_price_avg": 100, "currency": "EUR"}]})
    assert resp.status_code == 200, resp.text
    _prices(db, "CW8.PA", (200, 100), (0, 105))
    return account_id


@pytest.mark.parametrize(("days", "annualized"), [(29, False), (30, True)])
def test_annualized_return_needs_thirty_days(days, annualized):
    rate, period_days = annualized_return([(TODAY - timedelta(days=days), -1000.0), (TODAY, 1050.0)], TODAY)

    assert period_days == days
    assert (rate is not None) is annualized


def test_annualized_return_without_flow():
    assert annualized_return([], date(2026, 11, 16)) == (None, 0)


def test_overview_does_not_annualize_ten_days(client, db_session):
    _bought(client, db_session, 10)

    overview = _get(client, "/analytics/portfolio")

    assert overview["xirr_pct"] is None
    assert overview["performance_pct"] == 5.0


def test_forecast_and_fire_do_not_project_a_ten_day_return(client, db_session):
    _bought(client, db_session, 10)

    forecast = _get(client, "/analytics/wealth-forecast")

    assert (forecast["observed_investment_return_pct"], forecast["annual_return_pct"]) == (None, 0)
    assert forecast["final_base"] == 1050
    assert _get(client, "/analytics/fire")["nominal_return_pct"] == 0


def test_overview_annualizes_from_the_first_flow_of_all_accounts(client, db_session):
    _bought(client, db_session, 200)
    _bought(client, db_session, 10, name="PEA", ticker="AI.PA")

    # 1000 € placés 200 jours et 1000 € placés 10 jours : l'ensemble a 200 jours, il s'annualise
    assert _get(client, "/analytics/portfolio")["xirr_pct"] is not None


def test_overview_without_any_reliable_account_has_no_performance(client, db_session):
    account_id = _unreliable(client, db_session)
    assert _get(client, f"/analytics/portfolio/{account_id}")["performance_unreliable"] is True

    overview = _get(client, "/analytics/portfolio")

    assert (overview["performance_pct"], overview["xirr_pct"]) == (None, None)
    assert overview["value_eur"] == 1050


def test_overview_measures_performance_on_reliable_accounts_only(client, db_session):
    reliable = _get(client, f"/analytics/portfolio/{_bought(client, db_session, 200)}")
    _unreliable(client, db_session)

    overview = _get(client, "/analytics/portfolio")

    assert (overview["performance_pct"], overview["xirr_pct"]) == (reliable["performance_pct"], reliable["xirr_pct"])
    assert overview["value_eur"] == 2100


def test_forecast_gives_no_return_to_an_unreliable_account(client, db_session):
    _bought(client, db_session, 200)
    _unreliable(client, db_session)

    balances = {i["type"]: i["balance"] for i in _get(client, "/analytics/wealth-forecast")["return_breakdown"]}

    assert (balances["investissement"], balances["investissement_non_mesure"]) == (1050, 1050)
