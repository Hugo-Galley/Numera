"""Règle 12 : une saisie datée après aujourd'hui ne compte qu'à sa date (relevé futur, dépense future)."""
from datetime import datetime, timedelta

import pytest
from freezegun import freeze_time

from app.models.account import Account
from app.models.balance_snapshot import BalanceSnapshot
from app.models.transaction import Transaction

NOW = datetime(2026, 6, 15, 12, 0)


def _tx(account_id: int, day: datetime, amount: float) -> Transaction:
    return Transaction(account_id=account_id, date=day, month_label=day.strftime("%Y-%m"), type="Sortie",
                       merchant="Shop", amount=amount, currency="EUR", original_amount=amount, running_balance=0.0)


@freeze_time(NOW)
def test_investment_account_ignores_a_future_snapshot(client, db_session):
    account = Account(name="AV", type="assurance_vie", currency="EUR", active=True)
    db_session.add(account)
    db_session.flush()
    db_session.add_all([
        BalanceSnapshot(account_id=account.id, date=NOW - timedelta(days=3), current_value=1000.0),
        BalanceSnapshot(account_id=account.id, date=NOW + timedelta(days=10), current_value=9999.0),
    ])
    db_session.commit()

    response = client.get(f"/analytics/investments/{account.id}")
    assert response.status_code == 200, response.text
    detail = response.json()

    assert detail["totals"]["current_value"] == pytest.approx(1000.0)


@freeze_time(NOW)
def test_average_expense_ignores_future_expenses(client, db_session):
    account = Account(name="Courant", type="courant", currency="EUR", active=True)
    db_session.add(account)
    db_session.flush()
    db_session.add_all([_tx(account.id, NOW - timedelta(days=2), 10.0), _tx(account.id, NOW - timedelta(days=1), 30.0),
                        _tx(account.id, NOW + timedelta(days=5), 1000.0)])
    db_session.commit()

    summary = client.get("/analytics/account-flow-summary", params={"account_id": account.id}).json()

    assert summary["avg_expense"] == pytest.approx(20.0)
