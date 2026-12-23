"""Position détenue pour un tiers (`held_for` sur la position) : un seul compte, la part du tiers sort des totaux personnels."""
from datetime import timedelta

import pytest

import app.services.investissement.market.quotes as market_quotes
from app.domain.holdings import owned_quantity
from app.integrations import yahoo_finance
from app.models.portfolio_holding import PortfolioHolding
from app.repositories.investissement import security_prices
from tests.clock import FROZEN_NOW

pytestmark = pytest.mark.usefixtures("frozen_clock")


@pytest.fixture(autouse=True)
def offline_market(monkeypatch):
    async def no_chart(client, sym, params):
        return None

    async def fake_historical_rate(db, day, currency, base="EUR"):
        return 1.0

    monkeypatch.setattr(yahoo_finance, "fetch_chart", no_chart)
    monkeypatch.setattr("app.services.comptes.exchange_rates.get_historical_rate", fake_historical_rate)
    market_quotes._QUOTES_CACHE.clear()
    yield
    market_quotes._QUOTES_CACHE.clear()


def _iso(days_ago: int) -> str:
    return (FROZEN_NOW - timedelta(days=days_ago)).replace(microsecond=0).isoformat()


def _shared_account(client, db_session, *, axa=10, bnp=40):
    """Un compte : `axa` actions AXA et `bnp` actions BNP, achetées 20 €, cotées 30 € aujourd'hui."""
    account_id = client.post("/accounts", json={"name": "PEA", "type": "investissement", "currency": "EUR"}).json()["id"]
    lines = [{"ticker": t, "asset_name": t, "quantity": q, "buy_price_avg": 20.0, "currency": "EUR"}
             for t, q in (("CS.PA", axa), ("BNP.PA", bnp)) if q]
    resp = client.post("/holdings/baseline", json={"account_id": account_id, "date": _iso(200), "holdings": lines})
    assert resp.status_code == 200, resp.text
    for ticker in ("CS.PA", "BNP.PA"):
        for days_ago, close in ((200, 20.0), (0, 30.0)):
            security_prices.store_price(db_session, ticker, (FROZEN_NOW - timedelta(days=days_ago)).date(), close, "EUR")
    db_session.commit()
    return account_id


def _holding(db_session, account_id, ticker) -> PortfolioHolding:
    return db_session.query(PortfolioHolding).filter_by(account_id=account_id, ticker=ticker).one()


def _give(client, db_session, account_id, ticker, held_for="Maman", quantity=None):
    holding = _holding(db_session, account_id, ticker)
    resp = client.put(f"/holdings/{holding.id}", json={"held_for": held_for, "held_for_quantity": quantity})
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_owned_quantity_rules():
    assert owned_quantity(30, None, None) == 30
    assert owned_quantity(30, "Maman", None) == 0
    assert owned_quantity(30, "Maman", 10) == 20
    assert owned_quantity(30, "Maman", 50) == 0  # jamais négatif


def test_held_for_is_saved_on_the_holding_and_cleared(client, db_session):
    account_id = _shared_account(client, db_session)
    body = _give(client, db_session, account_id, "BNP.PA", quantity=15)
    assert body["held_for"] == "Maman"
    assert body["held_for_quantity"] == 15
    db_session.expire_all()
    assert _holding(db_session, account_id, "BNP.PA").held_for == "Maman"

    cleared = _give(client, db_session, account_id, "BNP.PA", held_for="  ")
    assert cleared["held_for"] is None
    assert cleared["held_for_quantity"] is None


def test_held_for_quantity_above_position_is_refused(client, db_session):
    account_id = _shared_account(client, db_session)
    holding = _holding(db_session, account_id, "CS.PA")
    resp = client.put(f"/holdings/{holding.id}", json={"held_for": "Maman", "held_for_quantity": 11})
    assert resp.status_code == 422


def test_whole_position_for_third_party_leaves_net_worth(client, db_session):
    account_id = _shared_account(client, db_session)  # 300 € à moi + 1200 € de BNP
    _give(client, db_session, account_id, "BNP.PA")

    assert client.get("/analytics/patrimoine-allocation").json()["net_patrimoine_eur"] == pytest.approx(300.0)
    budget = client.get("/analytics/budget").json()
    assert budget.get("kpis", budget)["solde_actuel"] == pytest.approx(300.0)
    # Le compte reste un seul compte, avec sa valeur totale
    assert client.get("/accounts").json()[0]["balance"] == pytest.approx(1500.0)


def test_account_portfolio_shows_total_and_third_party_share(client, db_session):
    account_id = _shared_account(client, db_session, axa=30, bnp=0)
    _give(client, db_session, account_id, "CS.PA", quantity=10)

    portfolio = client.get(f"/analytics/portfolio/{account_id}").json()
    assert portfolio["value_eur"] == pytest.approx(900.0)
    assert portfolio["own_value_eur"] == pytest.approx(600.0)
    assert portfolio["third_party_shares"] == [
        {"held_for": "Maman", "value_eur": pytest.approx(300.0), "cost_eur": pytest.approx(200.0),
         "unrealized_eur": pytest.approx(100.0)}
    ]
    line = portfolio["lines"][0]
    assert line["held_for"] == "Maman"
    assert line["held_for_quantity"] == 10
    assert line["held_for_value_eur"] == pytest.approx(300.0)


def test_portfolio_overview_counts_only_my_share(client, db_session):
    account_id = _shared_account(client, db_session)
    _give(client, db_session, account_id, "BNP.PA")

    overview = client.get("/analytics/portfolio").json()
    assert overview["value_eur"] == pytest.approx(300.0)
    assert overview["net_invested_eur"] == pytest.approx(200.0)
    assert overview["gain_eur"] == pytest.approx(100.0)
    assert overview["unrealized_eur"] == pytest.approx(100.0)
    assert overview["third_party_holdings"] == [{
        "held_for": "Maman", "account_id": account_id, "account_name": "PEA",
        "value_eur": pytest.approx(1200.0), "cost_eur": pytest.approx(800.0), "unrealized_eur": pytest.approx(400.0),
    }]


def test_investments_overview_counts_only_my_share(client, db_session):
    account_id = _shared_account(client, db_session)
    _give(client, db_session, account_id, "BNP.PA")

    overview = client.get("/analytics/investments").json()
    assert overview["total_current_value"] == pytest.approx(300.0)
    assert overview["items"][0]["net_invested"] == pytest.approx(200.0)


def test_diversity_scanner_counts_only_my_share(client, db_session):
    account_id = _shared_account(client, db_session, axa=30, bnp=0)
    _give(client, db_session, account_id, "CS.PA", quantity=10)

    scan = client.get("/analytics/diversity-scanner").json()
    assert scan["totals"]["stocks_eur"] == pytest.approx(600.0)
    assert scan["totals"]["wealth_eur"] == pytest.approx(600.0)


def test_held_for_survives_a_new_purchase(client, db_session):
    account_id = _shared_account(client, db_session)
    _give(client, db_session, account_id, "BNP.PA")
    resp = client.post("/investment-transactions", json={
        "account_id": account_id, "date": _iso(5), "type": "achat", "amount": 60.0, "ticker": "BNP.PA", "quantity": 2,
    })
    assert resp.status_code == 201, resp.text
    db_session.expire_all()
    assert _holding(db_session, account_id, "BNP.PA").held_for == "Maman"
