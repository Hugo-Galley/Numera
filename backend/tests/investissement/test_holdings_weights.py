"""Poids de chaque position dans le portefeuille listé (`weight_pct`), calculé par le backend."""
import pytest

from app.models.account import Account
from app.models.portfolio_holding import PortfolioHolding


@pytest.fixture()
def priced(monkeypatch):
    import app.services.investissement.holdings.enrich as enrich

    prices = {"CW8.PA": 100.0, "AI.PA": 50.0, "MC.PA": 250.0}

    async def fake_quotes(symbols, db=None):
        return {s.upper(): {"price": prices[s.upper()], "price_eur": prices[s.upper()], "type": "EQUITY",
                            "currency": "EUR", "stale": False} for s in symbols}

    monkeypatch.setattr(enrich, "get_market_quotes", fake_quotes)


def _holdings(db_session):
    pea = Account(name="PEA", type="investissement", currency="EUR")
    cto = Account(name="CTO", type="investissement", currency="EUR")
    db_session.add_all([pea, cto])
    db_session.flush()
    db_session.add_all([
        PortfolioHolding(account_id=pea.id, ticker="CW8.PA", asset_name="MSCI World", quantity=6, currency="EUR"),
        PortfolioHolding(account_id=pea.id, ticker="AI.PA", asset_name="Air Liquide", quantity=4, currency="EUR"),
        PortfolioHolding(account_id=cto.id, ticker="MC.PA", asset_name="LVMH", quantity=8, currency="EUR"),
    ])
    db_session.commit()
    return pea, cto


def test_weight_pct_is_the_share_of_the_listed_portfolio(client, db_session, priced):
    _holdings(db_session)
    # 600 + 200 + 2 000 = 2 800 € pour tous les comptes
    weights = {h["ticker"]: h["weight_pct"] for h in client.get("/holdings").json()}
    assert weights == {"CW8.PA": 21.43, "AI.PA": 7.14, "MC.PA": 71.43}


def test_weight_pct_of_one_account_uses_that_account_total(client, db_session, priced):
    pea, _ = _holdings(db_session)
    # PEA seul : 600 + 200 = 800 €
    weights = {h["ticker"]: h["weight_pct"] for h in client.get("/holdings", params={"account_id": pea.id}).json()}
    assert weights == {"CW8.PA": 75.0, "AI.PA": 25.0}
