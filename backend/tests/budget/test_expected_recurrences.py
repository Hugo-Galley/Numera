"""Récurrences d'un compte relié à une banque : reconnues dans les opérations reçues, jamais générées."""
import asyncio
from datetime import datetime, time, timedelta

import pytest

from app.models.bank_connection import BankLink, BankSession
from app.models.benefit import Benefit
from app.models.category import Category
from app.models.recurring_transaction import RecurringTransaction
from app.models.salary_config import SalaryConfig
from app.models.salary_month import SalaryMonth
from app.models.telecommuting_day import TelecommutingDay
from app.models.transaction import Transaction
from app.services.budget.benefit_generation import generate_benefit_transactions
from app.services.budget.expected import match_expected
from app.services.budget.recurring import generate_recurring_transactions
from app.services.budget.salary_generation import check_and_generate_pending_salaries, find_missing_salary_months
from tests.clock import FROZEN_NOW
from tests.comptes.banking_fakes import make_account

pytestmark = pytest.mark.usefixtures("frozen_clock")
TODAY = datetime.combine(FROZEN_NOW.date(), time.min)


def _day(offset):
    return TODAY + timedelta(days=offset)


def _link(db, account, uid="uid-1", since=-20):
    session = BankSession(aspsp_name="Banque Démo", country="FR", session_id=f"s-{uid}", status="active",
                          valid_until=_day(90))
    db.add(session)
    db.flush()
    db.add(BankLink(account_id=account.id, session_id=session.id, account_uid=uid, created_at=_day(since)))
    db.commit()


@pytest.fixture
def bank(db_session):
    account = make_account(db_session)
    _link(db_session, account)
    return account


def _rule(db, account, name="Matmut", amount=35.0, due=-2, type_="Sortie", **values):
    day = _day(due)
    rule = RecurringTransaction(account_id=account.id, name=name, type=type_, amount=amount, currency="EUR",
                                frequency="monthly", day_of_month=day.day, start_date=day, is_active=True,
                                auto_generate=values.pop("auto_generate", True), **values)
    db.add(rule)
    db.commit()
    return rule


def _op(db, account, label="MATMUT ROUEN 3056551 Prélèvement SEPA", amount=35.0, day=-2, type_="Sortie", **values):
    tx = Transaction(account_id=account.id, date=_day(day), month_label="x", type=type_, merchant=label,
                     original_merchant=label, amount=amount, original_amount=amount, currency="EUR", running_balance=0.0,
                     external_ref=values.pop("external_ref", f"{label}-{day}-{amount}"[:128]), **values)
    db.add(tx)
    db.commit()
    return tx


def _match(db):
    return asyncio.run(match_expected(db))


def _answer(client, rule, tx, accepted=True, **extra):
    return client.post(f"/recurring-transactions/{rule.id}/expected/answer",
                       json={"transaction_id": tx.id, "accepted": accepted, **extra})


def _expected(client):
    return client.get("/recurring-transactions/expected").json()


def _count(db, account):
    return db.query(Transaction).filter_by(account_id=account.id).count()


# --- Génération coupée ---

def test_nothing_is_generated_on_a_linked_account(db_session, bank):
    other = make_account(db_session, "Autre")
    _rule(db_session, bank)
    _rule(db_session, other, "Loyer")
    asyncio.run(generate_recurring_transactions(db_session))
    assert (_count(db_session, bank), _count(db_session, other)) == (0, 1)


def test_unlinking_resumes_without_catching_up(client, db_session, bank):
    _rule(db_session, bank, due=-10)
    assert client.delete(f"/banking/links/{bank.id}").status_code == 204
    asyncio.run(generate_recurring_transactions(db_session))
    assert _count(db_session, bank) == 0


def test_benefit_is_not_generated_on_a_linked_account(db_session, bank):
    db_session.add(Benefit(name="Prime", organization="CAF", amount=160.0, payment_day=1, match_pattern="CAF",
                           account_id=bank.id, auto_generate=True))
    db_session.commit()
    assert generate_benefit_transactions(db_session) == 0


# --- Questions et mémoire ---

def test_first_operation_asks_then_next_month_is_automatic(client, db_session, bank, frozen_clock):
    category = Category(name="Assurance", type="depense")
    db_session.add(category)
    db_session.commit()
    rule = _rule(db_session, bank, category_id=category.id)
    tx = _op(db_session, bank)
    assert _match(db_session) == 0
    question = _expected(client)["questions"][0]
    assert (question["recurring_name"], question["transaction_id"], question["amount_changed"]) == ("Matmut", tx.id, False)

    body = _answer(client, rule, tx).json()
    assert body["questions"] == []
    assert [r["transaction_id"] for r in body["recognized"]] == [tx.id]
    db_session.refresh(tx)
    assert (tx.recurring_transaction_id, tx.category_id, tx.amount) == (rule.id, category.id, 35.0)
    assert tx.merchant == "MATMUT ROUEN 3056551 Prélèvement SEPA"

    frozen_clock.tick(timedelta(days=31))
    later = _op(db_session, bank, "MATMUT ROUEN 9999999 Prélèvement SEPA", 36.0, day=29)
    assert _match(db_session) == 1
    db_session.refresh(later)
    assert later.recurring_transaction_id == rule.id


def test_a_refused_operation_is_not_asked_again(client, db_session, bank):
    rule = _rule(db_session, bank)
    tx = _op(db_session, bank)
    assert _answer(client, rule, tx, accepted=False).json()["questions"] == []
    db_session.refresh(tx)
    assert tx.recurring_transaction_id is None


def test_new_amount_can_become_the_recurring_amount(client, db_session, bank, fresh_db):
    rule = _rule(db_session, bank, amount=57.96)
    tx = _op(db_session, bank, amount=34.68)
    assert _expected(client)["questions"][0]["amount_changed"] is True
    assert _answer(client, rule, tx, update_amount=True).status_code == 200
    with fresh_db() as s:
        assert s.get(RecurringTransaction, rule.id).amount == 34.68


def test_answer_refuses_an_unrelated_operation(client, db_session, bank):
    rule = _rule(db_session, bank)
    income = _op(db_session, bank, type_="Entree")
    assert _answer(client, rule, income).status_code == 422
    assert client.post(f"/recurring-transactions/{rule.id}/expected/answer",
                       json={"transaction_id": 999, "accepted": True}).status_code == 404


def test_detaching_reopens_the_occurrence(client, db_session, bank):
    rule = _rule(db_session, bank)
    tx = _op(db_session, bank)
    _answer(client, rule, tx)
    body = client.delete(f"/recurring-transactions/expected/{tx.id}").json()
    assert (body["recognized"], body["questions"]) == ([], [])
    right = _op(db_session, bank, "ASSURANCE MATMUT", 35.0, day=-1)
    assert [q["transaction_id"] for q in _expected(client)["questions"]] == [right.id]


def test_nothing_received_after_a_week_is_an_alert_that_can_be_dismissed(client, db_session, bank):
    _rule(db_session, bank, due=-9)
    missing = _expected(client)["missing"]
    assert [m["recurring_name"] for m in missing] == ["Matmut"]
    actions = client.get("/analytics/actions").json()["actions"]
    assert missing[0]["action_id"] in [a["id"] for a in actions]
    client.post("/analytics/actions/dismiss", json={"id": missing[0]["action_id"]})
    assert _expected(client)["missing"] == []


def test_action_center_asks_the_question(client, db_session, bank):
    _rule(db_session, bank)
    tx = _op(db_session, bank)
    action = next(a for a in client.get("/analytics/actions").json()["actions"] if a["action_type"] == "modal_expected_recurring")
    assert action["metadata"]["transaction_id"] == tx.id


def test_occurrences_before_the_link_are_never_expected(client, db_session):
    account = make_account(db_session)
    _link(db_session, account, since=-1)
    _rule(db_session, account, due=-9)
    assert _expected(client)["missing"] == []


# --- Virements ---

def test_recognized_transfer_creates_its_counterpart_once(client, db_session, bank):
    savings = make_account(db_session, "Livret", "epargne")
    rule = _rule(db_session, bank, "Alimentation Livret", 150.0, transfer_to_account_id=savings.id)
    tx = _op(db_session, bank, "Virement automatique 1 Alimentation Livret A", 150.0)
    assert _answer(client, rule, tx).status_code == 200
    _match(db_session)
    credit = db_session.query(Transaction).filter_by(account_id=savings.id).one()
    db_session.refresh(tx)
    assert (credit.amount, credit.linked_transaction_id, credit.running_balance) == (150.0, tx.id, 150.0)
    assert (tx.is_transfer, tx.linked_transaction_id) == (True, credit.id)


def test_transfer_between_two_linked_accounts_joins_both_operations(client, db_session, bank):
    savings = make_account(db_session, "Livret", "epargne")
    _link(db_session, savings, "uid-2")
    rule = _rule(db_session, bank, "Alimentation Livret", 150.0, transfer_to_account_id=savings.id)
    tx = _op(db_session, bank, "Virement Alimentation Livret A", 150.0)
    _answer(client, rule, tx)
    assert _count(db_session, savings) == 0
    credit = _op(db_session, savings, "Virement reçu", 150.0, day=-1, type_="Entree")
    _match(db_session)
    db_session.refresh(tx)
    assert tx.linked_transaction_id == credit.id
    assert _count(db_session, savings) == 1


# --- Salaire ---

@pytest.fixture
def salary(db_session, bank):
    """Récurrence de paie au jour J-4, date du mois fixée à J-1, compte relié entre les deux."""
    db_session.query(BankLink).update({"created_at": _day(-3)})
    rule = _rule(db_session, bank, "Salaire", 1447.0, due=-4, type_="Entree", auto_generate=False)
    config = SalaryConfig(salary_account_id=bank.id, net_salary=1447.0, salary_recurring_id=rule.id)
    db_session.add(config)
    db_session.flush()
    label = _day(-1).strftime("%Y-%m")
    db_session.add(SalaryMonth(salary_config_id=config.id, month_label=label, salary_date=_day(-1).date()))
    db_session.add(TelecommutingDay(salary_config_id=config.id, date=_day(-4).date(), month_label=label))
    db_session.commit()
    return rule


def _summary(client):
    return client.get(f"/salary/summary/{_day(-1).year}/{_day(-1).month}").json()


def test_salary_comes_from_the_bank_and_the_bonus_is_ignored(client, db_session, bank, salary):
    assert asyncio.run(check_and_generate_pending_salaries(db_session)) == 0
    assert find_missing_salary_months(db_session, TODAY.date()) == []
    label = "AXA FRANCE 3048891 PAIE DU MOIS DE NOVEMBRE 2026"
    bonus = _op(db_session, bank, label, 90.25, day=-2, type_="Entree")
    pay = _op(db_session, bank, label, 1424.23, day=-1, type_="Entree")
    questions = _expected(client)["questions"]
    assert [(q["transaction_id"], q["can_update_amount"]) for q in questions] == [(pay.id, False)]
    _answer(client, salary, pay)
    db_session.refresh(bonus)
    assert bonus.recurring_transaction_id is None
    summary = _summary(client)
    assert (summary["from_bank"], summary["received_amount"], summary["is_generated"]) == (True, 1424.23, True)
    assert (summary["tt_days_count"], summary["ticket_credit"]) == (1, 10.5)


def test_telework_and_reset_never_touch_the_received_salary(client, db_session, bank, salary, fresh_db):
    pay = _op(db_session, bank, "AXA PAIE DU MOIS", 1424.23, day=-1, type_="Entree")
    _answer(client, salary, pay)
    month = _day(-1)
    db_session.query(Transaction).filter_by(id=pay.id).update({"month_label": month.strftime("%Y-%m")})
    db_session.commit()
    day = next(d for d in (month.replace(day=n) for n in range(1, 8)) if d.weekday() < 5)
    path = f"{month.year}/{month.month}"
    assert client.put(f"/salary/telecommuting/{path}", json={"dates": [day.date().isoformat()]}).status_code == 200
    assert client.delete(f"/salary/generate/{path}").status_code == 200
    assert client.post(f"/salary/generate/{path}").status_code == 400
    with fresh_db() as s:
        assert s.get(Transaction, pay.id).amount == 1424.23


def test_reading_does_not_grow_with_the_number_of_operations(client, db_session, bank, measure_queries):
    _rule(db_session, bank)
    _op(db_session, bank)
    _, few = measure_queries(lambda: _expected(client))
    for n in range(60):
        _op(db_session, bank, f"CARTE {n} BOULANGERIE", 2.0 + n, day=-(n % 10))
    for n in range(10):
        _rule(db_session, bank, f"Abonnement {n}x", 300.0 + n)
    _, many = measure_queries(lambda: _expected(client))
    assert many <= few + 1


# --- Prévisions et calendrier ---

def _projected(client, account):
    events = client.get(f"/analytics/cashflow-projection?days=20&account_id={account.id}").json()["events"]
    return [(e["name"], e["date"][:10], e["amount"]) for e in events if e["type"] == "recurring"]


def test_projection_drops_an_occurrence_already_paid_early(client, db_session, bank):
    rule = _rule(db_session, bank, due=2)
    assert _projected(client, bank) == [("Matmut", _day(2).date().isoformat(), 35.0)]
    _op(db_session, bank, day=-1, recurring_transaction_id=rule.id)
    assert _projected(client, bank) == []


def test_projection_keeps_a_late_occurrence_for_a_week(client, db_session, bank):
    _rule(db_session, bank, due=-3)
    _rule(db_session, bank, "Ancienne", due=-9)
    assert _projected(client, bank) == [("Matmut", _day(1).date().isoformat(), 35.0)]


def test_projection_uses_the_expected_salary_and_its_date(client, db_session, bank, salary):
    assert _projected(client, bank) == [("Salaire", _day(1).date().isoformat(), 1442.8)]


def test_calendar_does_not_repeat_an_occurrence_paid_another_day(client, db_session, bank):
    rule = _rule(db_session, bank, due=-3)
    _op(db_session, bank, day=-1, recurring_transaction_id=rule.id)
    events = client.get(f"/analytics/calendar?year={TODAY.year}&month={TODAY.month}&account_id={bank.id}").json()["events"]
    assert [e["is_projected"] for e in events] == [False]
