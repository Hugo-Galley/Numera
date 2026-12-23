"""Une route GET ne modifie aucune donnée métier : un jeton MCP « lecture seule » ne peut appeler que des GET.

Chaque GET est appelé sur une base où tout reste à faire (récurrence et aide échues, position sans profil). Seuls les
caches de cours et de taux peuvent être complétés par une lecture."""
from datetime import datetime

import pytest

from app.main import app
from app.models.account import Account
from app.models.benefit import Benefit
from app.models.investment_transaction import InvestmentTransaction
from app.models.portfolio_holding import PortfolioHolding
from app.models.recurring_transaction import RecurringTransaction
from app.models.transaction import Transaction

pytestmark = pytest.mark.usefixtures("frozen_clock")

CACHES = {"security_prices", "historical_exchange_rates"}
PATH_VALUES = {"year": "2026", "month": "11", "issue_id": "uncategorized-expenses", "ref": "x"}
QUERY = {
    "month": 11, "year": 2026, "month_a": 11, "year_a": 2026, "month_b": 10, "year_b": 2026, "account_id": 1, "annual_amount": 100,
    "q": "test", "query": "test", "symbol": "CW8.PA", "symbols": "CW8.PA", "ticker": "CW8.PA", "days": 30,
    "date": "2026-11-05T00:00:00", "amount": 10, "type": "Sortie",
    "trigger": "true",  # ancien paramètre qui générait les échéances
}


def _content(db) -> dict[str, list[tuple]]:
    metadata = Account.metadata
    return {t.name: sorted((tuple(r) for r in db.execute(t.select())), key=repr) for t in metadata.sorted_tables if t.name not in CACHES}


def test_no_get_route_writes_business_data(client, db_session, fresh_db):
    account = Account(name="Courant", type="courant", currency="EUR", active=True)
    broker = Account(name="CTO", type="investissement", currency="EUR", active=True)
    db_session.add_all([account, broker])
    db_session.flush()
    day = datetime(2026, 11, 5)
    db_session.add_all([
        RecurringTransaction(account_id=account.id, name="Spotify", type="Sortie", amount=10.0, currency="EUR", frequency="monthly",
                             day_of_month=5, start_date=day, is_active=True, auto_generate=True),
        Benefit(name="APL", organization="CAF", amount=180.0, payment_day=5, match_pattern="CAF", account_id=account.id, auto_generate=True),
        Transaction(account_id=account.id, date=day, month_label="Novembre", type="Sortie", merchant="CAFE", amount=3.0,
                    original_amount=3.0, currency="EUR", running_balance=-3.0),
        InvestmentTransaction(account_id=broker.id, date=day, type="versement", amount=500.0, original_amount=500.0, currency="EUR",
                              ticker="CW8.PA", quantity=1.0, unit_price=500.0, price_currency="EUR"),
        PortfolioHolding(account_id=broker.id, ticker="CW8.PA", asset_name="MSCI World", quantity=1.0, buy_price_avg=500.0, currency="EUR"),
    ])
    db_session.commit()
    with fresh_db() as s:
        before = _content(s)

    writing, called = [], 0
    for path, item in app.openapi()["paths"].items():
        if "get" not in item:
            continue
        names = [p["name"] for p in item["get"].get("parameters", []) if p["in"] == "path"]
        url = path
        for name in names:
            url = url.replace("{" + name + "}", PATH_VALUES.get(name, "1"))
        called += client.get(url, params=QUERY).status_code == 200
        db_session.rollback()
        with fresh_db() as s:
            after = _content(s)
        if after != before:
            writing.append(f"GET {path} : {sorted(t for t in after if after[t] != before[t])}")
            before = after

    assert writing == []
    assert called > 60  # sinon le test ne lit plus rien
