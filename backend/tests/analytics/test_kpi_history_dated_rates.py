"""kpi-history : un flux passé est converti en EUR au taux de sa date, pas au taux du jour."""
from datetime import date, datetime

import pytest
from freezegun import freeze_time

from app.integrations import currency as currency_module
from app.models.account import Account
from app.models.exchange_rate import HistoricalExchangeRate
from app.models.transaction import Transaction
from app.services.analytics.metrics import kpi_history
from app.services.comptes import exchange_rates


@pytest.fixture(autouse=True)
def _rates(monkeypatch):
    async def current(_base="EUR"):
        return {"EUR": 1.0, "USD": 1.0}  # taux du jour : 1 EUR = 1 USD

    async def no_series(*_args, **_kwargs):
        return {}

    monkeypatch.setattr(currency_module, "get_exchange_rates", current)
    monkeypatch.setattr(kpi_history, "get_exchange_rates", current)
    monkeypatch.setattr(exchange_rates, "get_exchange_rates", current)
    monkeypatch.setattr(exchange_rates, "fetch_rate_series", no_series)


@freeze_time("2026-06-15 12:00:00")
def test_mois_passe_converti_au_taux_du_mois(client, db_session):
    account = Account(name="US", type="courant", currency="USD", active=True)
    db_session.add(account)
    db_session.commit()
    db_session.add_all([
        Transaction(account_id=account.id, date=datetime(2026, 3, 10), amount=200.0, type="Sortie", merchant="Shop", month_label="2026-03", currency="USD", original_amount=200.0, running_balance=0.0),
        Transaction(account_id=account.id, date=datetime(2026, 6, 5), amount=100.0, type="Sortie", merchant="Shop", month_label="2026-06", currency="USD", original_amount=100.0, running_balance=0.0),
    ])
    # Mars : 1 EUR = 2 USD (tout le mois en base, rien à télécharger)
    for day in range(1, 32):
        db_session.add(HistoricalExchangeRate(date=date(2026, 3, day), currency="USD", rate=2.0))
    db_session.commit()

    rows = client.get("/analytics/kpi-history?months_count=6").json()
    by_month = {(r["year"], r["month"]): r for r in rows}

    assert by_month[(2026, 3)]["depenses"] == pytest.approx(100.0)  # 200 USD au taux de mars
    assert by_month[(2026, 6)]["depenses"] == pytest.approx(100.0)  # mois en cours : taux du jour
