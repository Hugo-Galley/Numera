"""Passage d'un abonnement mensuel à l'annuel : simulation, bascule de la récurrence, pas de fausse hausse."""
from datetime import datetime, timedelta

import pytest

from app.domain.finance import month_label_from_date
from app.models.account import Account
from app.models.recurring_transaction import RecurringTransaction
from app.models.transaction import Transaction
from app.services.budget.subscription_prices import detect_price_changes
from tests.clock import FROZEN_NOW

pytestmark = pytest.mark.usefixtures("frozen_clock")


def _subscription(db, frequency="monthly", amount=12.99, auto_generate=False):
    acc = Account(name="Courant", type="courant", currency="EUR", active=True)
    db.add(acc)
    db.commit()
    rule = RecurringTransaction(
        account_id=acc.id, name="Spotify", type="Sortie", amount=amount, currency="EUR", frequency=frequency,
        day_of_month=5, start_date=datetime(2026, 1, 5), excluded_months="8", auto_generate=auto_generate,
        last_generated_date=datetime(2026, 11, 5) if auto_generate else None,
    )
    db.add(rule)
    db.commit()
    return acc, rule


def test_simulation_compares_twelve_months_with_annual_price(client, db_session):
    _, rule = _subscription(db_session)

    res = client.get(f"/recurring-transactions/{rule.id}/annual-switch",
                     params={"annual_amount": 129.99, "remaining_amount": 0})

    assert res.status_code == 200
    body = res.json()
    assert body["monthly_amount"] == 12.99
    assert body["currency"] == "EUR"
    assert body["current_annual_cost"] == 155.88
    assert body["annual_saving"] == 25.89
    assert body["verdict"] == "worth_it"


def test_simulation_refuses_a_non_monthly_recurrence(client, db_session):
    _, rule = _subscription(db_session, frequency="yearly", amount=120)

    url = f"/recurring-transactions/{rule.id}/annual-switch"
    res = client.get(url, params={"annual_amount": 100})

    assert res.status_code == 422
    assert res.json()["detail"] == "Seul un abonnement mensuel peut passer à l'annuel"
    english = client.get(url, params={"annual_amount": 100}, headers={"Accept-Language": "en"})
    assert english.json()["detail"] == "Only a monthly subscription can switch to yearly billing"


def test_switch_turns_the_recurrence_into_a_yearly_payment(client, db_session, fresh_db):
    _, rule = _subscription(db_session)

    res = client.post(f"/recurring-transactions/{rule.id}/annual-switch",
                      json={"annual_amount": 129.99, "switch_date": "2026-12-01T00:00:00"})

    assert res.status_code == 200
    with fresh_db() as s:
        saved = s.get(RecurringTransaction, rule.id)
        assert saved.frequency == "yearly"
        assert saved.amount == 129.99
        assert saved.start_date == datetime(2026, 12, 1)
        assert saved.day_of_month == 1
        assert saved.excluded_months is None
        assert saved.frequency_changed_at == datetime(2026, 12, 1)


def test_switch_today_generates_the_annual_payment(client, db_session, fresh_db):
    _, rule = _subscription(db_session, auto_generate=True)
    today = FROZEN_NOW.replace(hour=0)

    res = client.post(f"/recurring-transactions/{rule.id}/annual-switch",
                      json={"annual_amount": 129.99, "switch_date": today.isoformat()})

    assert res.status_code == 200
    with fresh_db() as s:
        rows = s.query(Transaction).filter(Transaction.recurring_transaction_id == rule.id).all()
        assert [(r.date, r.amount) for r in rows] == [(today, 129.99)]


def test_switch_refuses_a_non_monthly_recurrence_and_writes_nothing(client, db_session, fresh_db):
    _, rule = _subscription(db_session, frequency="quarterly", amount=30)

    res = client.post(f"/recurring-transactions/{rule.id}/annual-switch",
                      json={"annual_amount": 100, "switch_date": "2026-12-01T00:00:00"})

    assert res.status_code == 422
    with fresh_db() as s:
        assert s.get(RecurringTransaction, rule.id).frequency == "quarterly"


def test_annual_payment_after_switch_is_not_a_price_increase(db_session):
    acc, rule = _subscription(db_session)
    switch = FROZEN_NOW - timedelta(days=3)
    for i, (day, amount) in enumerate([(-93, 12.99), (-63, 12.99), (-33, 12.99), (-3, 129.99)]):
        date = FROZEN_NOW + timedelta(days=day)
        db_session.add(Transaction(
            account_id=acc.id, date=date, month_label=month_label_from_date(date), type="Sortie", merchant="SPOTIFY",
            amount=amount, original_amount=amount, currency="EUR", running_balance=0.0,
            recurring_transaction_id=rule.id, id=1000 + i,
        ))
    rule.frequency, rule.amount, rule.frequency_changed_at = "yearly", 129.99, switch
    db_session.commit()

    assert detect_price_changes(db_session, now=FROZEN_NOW) == []
