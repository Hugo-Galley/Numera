"""Scanner de diversification : le GET ne fait que lire ; l'enrichissement (profils ETF créés et rattachés, titres
complétés par Yahoo, référence de marché) passe par `POST /analytics/diversity-scanner/refresh` et la tâche de fond."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.integrations import yahoo_finance
from app.models.account import Account
from app.models.etf_profile import EtfProfile
from app.models.portfolio_holding import PortfolioHolding
from app.models.security import Security
from app.services.investissement import etf_composition
from app.services.investissement.market import quotes as market_quotes

ROUTE = "/analytics/diversity-scanner"


@pytest.fixture(autouse=True)
def _offline_sources(monkeypatch):
    async def fake_quotes(symbols, db=None):
        return {s.upper(): {"price_eur": 100.0, "type": "ETF" if s.upper() == "NEWETF.PA" else "EQUITY"}
                for s in symbols}

    async def unavailable(*_args, **_kwargs):
        raise etf_composition.CompositionUnavailable("sources en échec")

    monkeypatch.setattr(market_quotes, "get_market_quotes", fake_quotes)
    monkeypatch.setattr(etf_composition, "_collect", unavailable)


@pytest.fixture
def yahoo_calls(monkeypatch) -> list[str]:
    calls: list[str] = []

    async def fake_profile(symbol):
        calls.append(symbol)
        return {"country": "USA", "sector": "Technologie"}

    monkeypatch.setattr(yahoo_finance, "fetch_asset_profile", fake_profile)
    return calls


def _setup(db: Session) -> Account:
    account = Account(name="CTO", type="investissement", currency="EUR", active=True)
    db.add(account)
    db.commit()
    db.add_all([
        PortfolioHolding(account_id=account.id, ticker="AAPL", asset_name="Apple Inc", isin="US0378331005",
                         quantity=10.0, buy_price_avg=100.0, currency="EUR"),
        PortfolioHolding(account_id=account.id, ticker="NEWETF.PA", asset_name="Nouveau fonds", quantity=5.0,
                         buy_price_avg=100.0, currency="EUR"),
    ])
    db.commit()
    return account


def _commits(db: Session) -> list[int]:
    count = [0]

    @event.listens_for(db.get_bind(), "commit")
    def _on_commit(_conn):
        count[0] += 1

    return count


def test_get_scanner_writes_nothing(client: TestClient, db_session: Session, yahoo_calls):
    _setup(db_session)
    commits = _commits(db_session)

    response = client.get(ROUTE)

    assert response.status_code == 200
    assert yahoo_calls == []
    assert commits[0] == 0
    db_session.expire_all()
    assert db_session.query(Security).count() == 0
    assert db_session.query(EtfProfile).count() == 0
    assert all(h.etf_profile_id is None for h in db_session.query(PortfolioHolding))


def test_refresh_enriches_then_get_reads_it(client: TestClient, db_session: Session, yahoo_calls):
    _setup(db_session)

    response = client.post(f"{ROUTE}/refresh")

    assert response.status_code == 200
    assert response.json() == {"profiles_attached": 1, "securities_enriched": 1}
    assert yahoo_calls == ["AAPL"]
    db_session.expire_all()
    fund = db_session.query(PortfolioHolding).filter_by(ticker="NEWETF.PA").one()
    assert fund.etf_profile_id is not None
    assert db_session.get(Security, "US0378331005").country == "USA"
    data = client.get(ROUTE).json()
    assert {c["name"] for c in data["countries"]} >= {"USA"}


def test_refresh_attaches_existing_profiles_in_one_commit(client: TestClient, db_session: Session, yahoo_calls):
    account = Account(name="CTO", type="investissement", currency="EUR", active=True)
    db_session.add(account)
    db_session.commit()
    for i in range(5):
        ticker = f"FND{i}.PA"
        db_session.add(EtfProfile(name=ticker, ticker=ticker, aliases="[]"))
        db_session.add(PortfolioHolding(account_id=account.id, ticker=ticker, asset_name=ticker, quantity=1.0,
                                        buy_price_avg=10.0, currency="EUR"))
    db_session.commit()
    commits = _commits(db_session)

    assert client.post(f"{ROUTE}/refresh").json()["profiles_attached"] == 5

    assert commits[0] == 1
