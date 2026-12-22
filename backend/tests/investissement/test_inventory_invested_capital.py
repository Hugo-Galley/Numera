"""Capital investi d'un inventaire : coût EUR saisi prioritaire ; un PRU manquant n'affecte que sa ligne."""
from datetime import timedelta

import pytest

import app.services.investissement.market.quotes as market_quotes
from app.integrations import yahoo_finance
from app.repositories.investissement import security_prices
from tests.clock import FROZEN_NOW

pytestmark = pytest.mark.usefixtures("frozen_clock")

BASELINE = (FROZEN_NOW - timedelta(days=199)).date()


@pytest.fixture(autouse=True)
def offline_market(monkeypatch):
    async def no_chart(client, sym, params):
        return None

    async def fake_historical_rate(db, day, currency, base="EUR"):
        return {"EUR": 1.0, "USD": 1.25}[currency]

    monkeypatch.setattr(yahoo_finance, "fetch_chart", no_chart)
    monkeypatch.setattr("app.services.comptes.exchange_rates.get_historical_rate", fake_historical_rate)
    market_quotes._QUOTES_CACHE.clear()
    yield
    market_quotes._QUOTES_CACHE.clear()


def _inventory(client, *lines, currency="EUR"):
    account_id = client.post("/accounts", json={"name": "CTO", "type": "investissement", "currency": currency}).json()["id"]
    resp = client.post("/holdings/baseline", json={
        "account_id": account_id, "date": f"{BASELINE}T00:00:00",
        "holdings": [{"asset_name": line["ticker"], "currency": "EUR", **line} for line in lines]})
    assert resp.status_code == 200, resp.text
    return account_id


def _prices(db, ticker, opening, current, currency="EUR"):
    security_prices.store_price(db, ticker, BASELINE, opening, currency)
    security_prices.store_price(db, ticker, FROZEN_NOW.date(), current, currency)
    db.commit()


def _portfolio(client, account_id):
    resp = client.get(f"/analytics/portfolio/{account_id}")
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_entered_eur_cost_is_the_invested_capital(client, db_session):
    """PRU 100 $, coût saisi 900 € : 900 € investis, pas 1000 $ au taux du Point Zéro (800 €)."""
    account_id = _inventory(client, {"ticker": "AAPL", "quantity": 10, "buy_price_avg": 100, "currency": "USD", "cost_basis_eur": 900})
    _prices(db_session, "AAPL", 100, 120, "USD")

    p = _portfolio(client, account_id)

    assert p["net_invested"] == 900
    assert p["gain"] == pytest.approx(p["unrealized_eur"], abs=0.01)


def test_entered_eur_cost_is_converted_to_the_account_currency(client, db_session):
    account_id = _inventory(client, {"ticker": "AAPL", "quantity": 10, "buy_price_avg": 100, "currency": "USD", "cost_basis_eur": 900},
                            currency="USD")
    _prices(db_session, "AAPL", 100, 120, "USD")

    assert _portfolio(client, account_id)["net_invested"] == 1125  # 900 € × 1,25


def test_missing_cost_only_affects_its_own_line(client, db_session):
    """Ligne connue au PRU (800) + ligne sans PRU à sa valeur d'ouverture (100) = 900 investis, signalés approximatifs."""
    account_id = _inventory(client, {"ticker": "CW8.PA", "quantity": 10, "buy_price_avg": 80}, {"ticker": "CS.PA", "quantity": 10})
    _prices(db_session, "CW8.PA", 100, 120)
    _prices(db_session, "CS.PA", 10, 10)

    p = _portfolio(client, account_id)

    assert (p["net_invested"], p["gain"], p["unrealized_eur"]) == (900, 400, 400)
    assert p["lines_without_cost"] == ["CS.PA"]
    assert [w for w in p["warnings"] if "CS.PA" in w and "approximatif" in w]


def test_missing_cost_warning_follows_the_language(client, db_session):
    account_id = _inventory(client, {"ticker": "CS.PA", "quantity": 10})
    _prices(db_session, "CS.PA", 10, 12)

    p = client.get(f"/analytics/portfolio/{account_id}", headers={"Accept-Language": "en"}).json()

    assert p["net_invested"] == 100
    assert [w for w in p["warnings"] if "CS.PA" in w and "approximate" in w]


def test_complete_inventory_has_no_approximation_warning(client, db_session):
    account_id = _inventory(client, {"ticker": "CW8.PA", "quantity": 10, "buy_price_avg": 80})
    _prices(db_session, "CW8.PA", 100, 120)

    assert _portfolio(client, account_id)["warnings"] == []


def test_a_zero_point_statement_keeps_its_own_invested_capital(client, db_session):
    """Relevé Point Zéro : c'est lui le capital investi, le PRU manquant n'y change rien et n'est pas signalé comme tel."""
    account_id = _inventory(client, {"ticker": "CS.PA", "quantity": 10})
    _prices(db_session, "CS.PA", 10, 12)
    client.post("/balance-snapshots/set-zero-point", json={
        "account_id": account_id, "date": f"{BASELINE}T00:00:00", "current_value": 130})

    p = _portfolio(client, account_id)

    assert p["net_invested"] == 130
    assert not [w for w in p["warnings"] if "approximatif" in w]
