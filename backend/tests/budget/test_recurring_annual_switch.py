"""Passage d'un abonnement mensuel à l'annuel : simulation, bascule de la récurrence, pas de fausse hausse."""
from datetime import datetime, timedelta

import pytest

from app.domain.finance import month_label_from_date
from app.models.account import Account
from app.models.recurring_transaction import RecurringTransaction
from app.models.transaction import Transaction
from app.services.budget.subscription_prices import detect_price_changes
from tests.api_data import account, get, ok, recurring
from tests.clock import FROZEN_NOW

pytestmark = pytest.mark.usefixtures("frozen_clock")


def _subscription(db, frequency="monthly", amount=12.99, auto_generate=False, excluded_months="8"):
    acc = Account(name="Courant", type="courant", currency="EUR", active=True)
    db.add(acc)
    db.commit()
    rule = RecurringTransaction(
        account_id=acc.id, name="Spotify", type="Sortie", amount=amount, currency="EUR", frequency=frequency,
        day_of_month=5, start_date=datetime(2026, 1, 5), excluded_months=excluded_months, auto_generate=auto_generate,
        last_generated_date=datetime(2026, 11, 5) if auto_generate else None,
    )
    db.add(rule)
    db.commit()
    return acc, rule


def test_simulation_compares_twelve_months_with_annual_price(client, db_session):
    _, rule = _subscription(db_session, excluded_months=None)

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


# ── Passage à une autre date qu'aujourd'hui (abonnement de 10 € prélevé le 5, horloge au 16 novembre) ──


def _spotify(client, **extra):
    account_id = account(client)
    return account_id, recurring(client, account_id, "SPOTIFY", 10, "2026-10-05", auto_generate=True, **extra)


def _switch(client, rule_id, day, amount=100):
    return client.post(f"/recurring-transactions/{rule_id}/annual-switch", json={"annual_amount": amount, "switch_date": day})


def _payments(fresh_db):
    with fresh_db() as s:
        return [(t.date.date().isoformat(), t.amount) for t in s.query(Transaction).order_by(Transaction.date, Transaction.id)]


def test_future_switch_keeps_the_monthly_payments_until_then(client, frozen_clock, fresh_db):
    account_id, rule_id = _spotify(client)

    yearly = ok(_switch(client, rule_id, "2027-01-10T00:00:00"))

    assert (yearly["frequency"], yearly["amount"], yearly["start_date"]) == ("yearly", 100, "2027-01-10T00:00:00")
    events = get(client, "/analytics/cashflow-projection", days=60, account_id=account_id)["events"]
    assert [(e["date"][:10], e["amount"]) for e in events] == [("2026-12-05", 10), ("2027-01-05", 10), ("2027-01-10", 100)]
    frozen_clock.move_to(datetime(2027, 1, 12, 10))
    ok(client.post("/recurring-transactions/trigger"))
    assert _payments(fresh_db) == [
        ("2026-10-05", 10), ("2026-11-05", 10), ("2026-12-05", 10), ("2027-01-05", 10), ("2027-01-10", 100)]


def test_future_switch_replaces_the_monthly_payment_of_the_same_day(client, frozen_clock, fresh_db):
    _, rule_id = _spotify(client)
    ok(_switch(client, rule_id, "2027-01-05T09:30:00"))
    frozen_clock.move_to(datetime(2027, 1, 12, 10))
    ok(client.post("/recurring-transactions/trigger"))
    assert _payments(fresh_db)[2:] == [("2026-12-05", 10), ("2027-01-05", 100)]


def test_planned_switch_is_counted_once_in_the_subscriptions_cost(client, frozen_clock):
    _, rule_id = _spotify(client)
    ok(_switch(client, rule_id, "2027-01-10T00:00:00"))

    before = get(client, "/analytics/subscriptions")
    assert (before["total_monthly"], before["total_annual"]) == (10, 120)

    frozen_clock.move_to(datetime(2027, 1, 12, 10))
    ok(client.post("/recurring-transactions/trigger"))
    after = get(client, "/analytics/subscriptions")
    assert (after["total_monthly"], after["total_annual"], after["price_changes"]) == (8.33, 100, [])


def test_planned_switch_is_neither_a_new_nor_a_stopped_subscription_in_the_yearly_review(client, frozen_clock):
    _, rule_id = _spotify(client)
    ok(_switch(client, rule_id, "2027-01-10T00:00:00"))
    frozen_clock.move_to(datetime(2027, 4, 12, 10))
    ok(client.post("/recurring-transactions/trigger"))

    review = get(client, "/analytics/wrapped", year=2027)
    assert (review["new_subscriptions"], review["stopped_subscriptions"]) == ([], [])


def test_second_switch_is_refused_while_one_is_planned(client, db_session):
    _, rule_id = _spotify(client)
    ok(_switch(client, rule_id, "2027-01-10T00:00:00"))

    again = _switch(client, rule_id, "2026-12-20T00:00:00")

    assert again.status_code == 422
    assert "déjà prévu" in again.json()["detail"]
    assert db_session.query(RecurringTransaction).count() == 2


def test_past_switch_generates_the_annual_payment(client, fresh_db):
    """Payé le 3, saisi le 16 alors que la mensualité du 5 est déjà générée : les 100 € existent, à leur date."""
    account_id, rule_id = _spotify(client)
    ok(_switch(client, rule_id, "2026-11-03T00:00:00"))
    assert _payments(fresh_db) == [("2026-10-05", 10), ("2026-11-03", 100), ("2026-11-05", 10)]
    assert get(client, f"/accounts/{account_id}")["balance"] == -120
    ok(client.post("/recurring-transactions/trigger"))
    assert len(_payments(fresh_db)) == 3


def test_switch_after_the_end_date_is_refused(client, db_session, fresh_db):
    _, rule_id = _spotify(client, end_date="2026-12-31T00:00:00")

    refused = _switch(client, rule_id, "2027-01-10T00:00:00")

    assert refused.status_code == 422
    assert "date de fin" in refused.json()["detail"]
    db_session.rollback()
    with fresh_db() as s:
        assert s.query(RecurringTransaction).one().frequency == "monthly"
    assert _switch(client, rule_id, "2026-12-31T00:00:00").status_code == 200  # le jour même est inclus


def test_simulation_ignores_the_excluded_months(client):
    _, rule_id = _spotify(client, excluded_months=[7, 8])
    sim = get(client, f"/recurring-transactions/{rule_id}/annual-switch", annual_amount=110)
    assert (sim["billed_months"], sim["current_annual_cost"], sim["annual_saving"], sim["verdict"]) == (10, 100, -10, "not_worth_it")


def test_subscriptions_cost_ignores_the_excluded_months(client):
    _spotify(client, excluded_months=[7, 8])
    costs = get(client, "/analytics/subscriptions")
    assert (costs["total_annual"], costs["total_monthly"]) == (100, 8.33)


def test_payment_on_the_end_date_is_generated_then_the_subscription_leaves_the_total(client, frozen_clock, fresh_db):
    _spotify(client, end_date="2026-11-05T00:00:00")
    assert _payments(fresh_db) == [("2026-10-05", 10), ("2026-11-05", 10)]
    assert get(client, "/analytics/subscriptions")["total_monthly"] == 0
