"""Dépenses récurrentes repérées : ce qui est proposé, et l'effet de chaque réponse en base."""
import asyncio
import contextlib
import threading
from datetime import datetime, time, timedelta

import pytest

from app.core.errors import BusinessRuleError
from app.models.bank_connection import BankLink, BankSession
from app.models.category import Category
from app.models.investment_transaction import InvestmentTransaction
from app.models.recurring_decision import RecurringDecision
from app.models.recurring_transaction import RecurringTransaction
from app.models.transaction import Transaction
from app.repositories.budget import subscription_detection as detection_repo
from app.schemas.detected_subscription import DetectedAnswer
from app.services.budget.expected import attach_confirmed, match_expected
from app.services.budget.recurring import generate_recurring_transactions
from app.services.budget.subscription_detection import answer_detected, detect_subscriptions
from tests.clock import FROZEN_NOW
from tests.comptes.banking_fakes import make_account

pytestmark = pytest.mark.usefixtures("frozen_clock")
TODAY = datetime.combine(FROZEN_NOW.date(), time.min)  # 16 novembre 2026
MONTHLY = (datetime(2026, 9, 5), datetime(2026, 10, 5), datetime(2026, 11, 5))


def _tx(db, account, day, label="NETFLIX.COM 4412", amount=13.49, **values):
    tx = Transaction(account_id=account.id, date=day, month_label="x", type=values.pop("type_", "Sortie"), merchant=label,
                     original_merchant=label, amount=amount, original_amount=values.pop("original_amount", amount),
                     currency=values.pop("currency", "EUR"), running_balance=0.0, **values)
    db.add(tx)
    return tx


def _series(db, account, days=MONTHLY, **values):
    rows = [_tx(db, account, day, **values) for day in days]
    db.commit()
    return rows


def _link(db, account):
    session = BankSession(aspsp_name="Banque Démo", country="FR", session_id="s-1", status="active",
                          valid_until=TODAY + timedelta(days=90))
    db.add(session)
    db.flush()
    db.add(BankLink(account_id=account.id, session_id=session.id, account_uid="uid-1", created_at=TODAY - timedelta(days=80)))
    db.commit()


@pytest.fixture
def account(db_session):
    return make_account(db_session)


def _names(db, **scope):
    return [d.name for d in detect_subscriptions(db, **scope)]


def _answer(client, account, key, answer="subscription"):
    return client.post("/recurring-transactions/detected/answer", json={"account_id": account.id, "key": key, "answer": answer})


def _key(db):
    [found] = detect_subscriptions(db)
    return found.key


# --- Ce qui est proposé ---

def test_a_monthly_payment_is_proposed_with_its_rhythm(db_session, account):
    _series(db_session, account)
    [found] = detect_subscriptions(db_session)
    assert (found.name, found.amount, found.currency, found.frequency, found.occurrences, found.amount_varies) == (
        "NETFLIX.COM", 13.49, "EUR", "monthly", 3, False)
    assert (found.account_name, found.last_date) == ("BRED", MONTHLY[-1].date())


@pytest.mark.parametrize("values", [
    {"type_": "Entree"}, {"is_transfer": True}, {"is_subscription_ignored": True}, {"reimbursement_offset": 13.49},
])
def test_what_is_never_proposed(db_session, account, values):
    _series(db_session, account, **values)
    assert _names(db_session) == []


def test_third_party_and_closed_accounts_are_never_proposed(db_session, account):
    _series(db_session, account)
    account.held_for = "Maman"
    db_session.commit()
    assert _names(db_session) == _names(db_session, account_id=account.id) == []
    account.held_for, account.active = None, False
    db_session.commit()
    assert _names(db_session) == []


def test_savings_categories_are_not_subscriptions(db_session, account):
    savings = Category(name="Epargne", type="depense", role="epargne")
    db_session.add(savings)
    db_session.commit()
    _series(db_session, account, category_id=savings.id)
    assert _names(db_session) == []


def test_possible_bank_duplicates_and_upcoming_payments_do_not_count_twice(db_session, account):
    first = _tx(db_session, account, MONTHLY[1])
    db_session.flush()
    _tx(db_session, account, MONTHLY[2], possible_duplicate_of_id=first.id)
    _tx(db_session, account, TODAY + timedelta(days=1))
    db_session.commit()
    assert _names(db_session) == []


@pytest.mark.parametrize("into", ["livret", "titres"])
def test_an_unlinked_internal_transfer_is_not_proposed(db_session, account, into):
    other = make_account(db_session, "Autre", "epargne" if into == "livret" else "investissement")
    _series(db_session, account, label="VIR PERMANENT MOI", amount=150.0)
    assert len(_names(db_session)) == 1
    for day in MONTHLY:
        when = day + timedelta(days=1)
        if into == "livret":
            _tx(db_session, other, when, "VIR RECU", 150.0, type_="Entree")
        else:
            db_session.add(InvestmentTransaction(account_id=other.id, date=when, type="versement", amount=150.0,
                                                 currency="EUR", original_amount=150.0))
    db_session.commit()
    assert _names(db_session) == []


def test_what_a_recurring_already_covers_is_not_proposed(db_session, account):
    _series(db_session, account)
    db_session.add(RecurringTransaction(account_id=account.id, name="Netflix", type="Sortie", amount=11.99, currency="EUR",
                                        frequency="monthly", day_of_month=5, start_date=MONTHLY[0], is_active=False))
    db_session.commit()
    assert _names(db_session) == []


def test_foreign_price_is_read_in_its_own_currency(db_session, account):
    for day, debit in zip(MONTHLY, (18.4, 18.9, 18.1), strict=True):
        _tx(db_session, account, day, "CLAUDE.AI", debit, original_amount=20.0, currency="USD")
    db_session.commit()
    [found] = detect_subscriptions(db_session)
    assert (found.amount, found.currency, found.amount_varies) == (20.0, "USD", False)


@pytest.mark.parametrize(("amounts", "varies"), [((13.49, 15.99, 15.99), False), ((60.0, 72.0, 61.0), True)])
def test_a_settled_price_change_is_not_a_varying_amount(db_session, account, amounts, varies):
    for day, amount in zip(MONTHLY, amounts, strict=True):
        _tx(db_session, account, day, amount=amount)
    db_session.commit()
    assert [d.amount_varies for d in detect_subscriptions(db_session)] == [varies]


def test_query_count_does_not_follow_history(db_session, account, measure_queries):
    def fill(names):
        for name in names:
            _series(db_session, account, label=f"SERVICE {name}")
    fill(["ALPHA", "BRAVO"])
    few, before = measure_queries(lambda: detect_subscriptions(db_session))
    fill([a + b for a in "ABCDEFGH" for b in ("LIMA", "MIKE", "NOVEMBRE", "OSCAR")])
    many, after = measure_queries(lambda: detect_subscriptions(db_session))
    assert (len(few), len(many)) == (2, 34)
    assert after == before


# --- Oui ---

@pytest.mark.parametrize(("answer", "kind"), [("subscription", "subscriptions"), ("recurring", "other")])
def test_yes_creates_the_recurring_and_attaches_the_past(client, db_session, account, fresh_db, answer, kind):
    category = Category(name="Loisirs", type="depense")
    db_session.add(category)
    db_session.commit()
    rows = _series(db_session, account, category_id=category.id)
    ids = [t.id for t in rows]

    body = _answer(client, account, _key(db_session), answer).json()

    with fresh_db() as s:
        rule = s.query(RecurringTransaction).one()
        assert body == {"recurring_id": rule.id}
        assert (rule.kind, rule.name, rule.amount, rule.frequency, rule.day_of_month, rule.category_id, rule.is_active) == (
            kind, "NETFLIX.COM", 13.49, "monthly", 5, category.id, True)
        attached = s.query(Transaction).filter(Transaction.recurring_transaction_id == rule.id).all()
        assert sorted(t.id for t in attached) == ids
        assert all(t.is_recurring and t.amount == 13.49 for t in attached)
        assert s.query(Transaction).count() == 3
        assert detect_subscriptions(s) == []


def test_answering_twice_creates_one_recurring(client, db_session, account):
    _series(db_session, account)
    key = _key(db_session)
    assert _answer(client, account, key).status_code == 200
    assert _answer(client, account, key).status_code == 422
    assert db_session.query(RecurringTransaction).count() == 1


def test_two_simultaneous_answers_create_one_recurring(db_session, account, fresh_db, monkeypatch):
    _series(db_session, account)
    payload = DetectedAnswer(account_id=account.id, key=_key(db_session), answer="subscription")
    barrier, read, results = threading.Barrier(2), detection_repo.free_payments, []

    def read_together(*args):
        rows = read(*args)
        with contextlib.suppress(threading.BrokenBarrierError):  # rompue : l'autre attend le verrou, c'est voulu
            barrier.wait(timeout=1)
        return rows

    monkeypatch.setattr(detection_repo, "free_payments", read_together)

    def run():
        with fresh_db() as session:
            try:
                results.append(answer_detected(session, payload).recurring_id is not None)
            except BusinessRuleError:
                results.append(False)

    threads = [threading.Thread(target=run) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)
    assert sorted(results) == [False, True]
    assert db_session.query(RecurringTransaction).count() == 1


def test_unknown_account_is_refused(client, db_session, account):
    response = client.post("/recurring-transactions/detected/answer", json={"account_id": 999, "key": "999-x", "answer": "no"})
    assert response.status_code == 404


@pytest.mark.parametrize("linked", [True, False])
def test_yes_never_generates_nor_catches_up(client, db_session, account, linked):
    """Dernier paiement le 5 octobre : l'échéance du 5 novembre n'est ni créée, ni réclamée."""
    if linked:
        _link(db_session, account)
    _series(db_session, account, [datetime(2026, m, 5) for m in (7, 8, 9, 10)])
    _answer(client, account, _key(db_session))
    asyncio.run(generate_recurring_transactions(db_session))
    assert db_session.query(Transaction).count() == 4
    db_session.query(RecurringTransaction).update({"auto_generate": True})  # l'utilisateur l'active ensuite
    db_session.commit()
    asyncio.run(generate_recurring_transactions(db_session))
    assert db_session.query(Transaction).count() == 4
    assert client.get("/recurring-transactions/expected").json()["missing"] == []


@pytest.mark.parametrize("linked", [True, False])
def test_next_payments_are_recognized_without_a_question(client, db_session, account, frozen_clock, linked):
    if linked:
        _link(db_session, account)
    _series(db_session, account)
    rule_id = _answer(client, account, _key(db_session)).json()["recurring_id"]

    frozen_clock.tick(timedelta(days=22))  # 8 décembre
    later = _tx(db_session, account, datetime(2026, 12, 7), "NETFLIX.COM 9907", 13.99)
    other = _tx(db_session, account, datetime(2026, 12, 6), "NETFLIX.COM 9907", 60.0)
    db_session.commit()
    asyncio.run(match_expected(db_session))
    attach_confirmed(db_session)

    db_session.refresh(later)
    db_session.refresh(other)
    assert (later.recurring_transaction_id, later.is_recurring, other.recurring_transaction_id) == (rule_id, True, None)
    assert client.get("/recurring-transactions/expected").json()["questions"] == []
    assert _names(db_session) == []


def test_a_varying_bill_stays_recognized_on_a_linked_account(client, db_session, account, frozen_clock):
    _link(db_session, account)
    for day, amount in zip(MONTHLY, (60.0, 72.0, 61.0), strict=True):
        _tx(db_session, account, day, "EDF CLIENTS", amount)
    db_session.commit()
    [found] = detect_subscriptions(db_session)
    assert found.amount_varies is True
    _answer(client, account, found.key, "recurring")
    frozen_clock.tick(timedelta(days=22))
    later = _tx(db_session, account, datetime(2026, 12, 5), "EDF CLIENTS", 73.0)
    db_session.commit()
    asyncio.run(match_expected(db_session))
    db_session.refresh(later)
    assert later.recurring_transaction_id is not None


def test_yearly_recurring_keeps_its_date(client, db_session, account):
    _series(db_session, account, [datetime(2025, 3, 2), datetime(2026, 3, 4)], label="ASSURANCE HABITATION", amount=120.0)
    _answer(client, account, _key(db_session), "recurring")
    row = client.get("/analytics/subscriptions").json()["subscriptions"][0]
    assert (row["frequency"], row["next_occurrence"][:10], row["status"], row["monthly_cost"]) == ("yearly", "2027-03-04", "active", 10.0)


# --- Non ---

def test_no_is_remembered_for_the_next_payments(client, db_session, account, frozen_clock):
    _series(db_session, account)
    assert _answer(client, account, _key(db_session), "no").json() == {"recurring_id": None}
    assert db_session.query(RecurringTransaction).count() == db_session.query(RecurringDecision).count() == 0
    assert _names(db_session) == []

    for month in (12, 13, 14, 15):
        frozen_clock.tick(timedelta(days=30))
        year, m = divmod(month - 1, 12)
        _tx(db_session, account, datetime(2026 + year, m + 1, 5), "NETFLIX.COM 5521", 13.99)
        db_session.commit()
        assert _names(db_session) == []


def test_no_survives_a_long_break(client, db_session, account, frozen_clock):
    _series(db_session, account)
    _answer(client, account, _key(db_session), "no")
    frozen_clock.tick(timedelta(days=900))  # 4 mai 2029 : les paiements refusés sont hors de la fenêtre lue
    _series(db_session, account, [datetime(2029, m, 2) for m in (2, 3, 4)])
    assert _names(db_session) == []


def test_no_leaves_another_subscription_of_the_same_label(client, db_session, account):
    _series(db_session, account, label="APPLE.COM/BILL", amount=2.99)
    _series(db_session, account, [d + timedelta(days=7) for d in MONTHLY], label="APPLE.COM/BILL", amount=10.99)
    small = next(d for d in detect_subscriptions(db_session) if d.amount == 2.99)
    _answer(client, account, small.key, "no")
    assert [d.amount for d in detect_subscriptions(db_session)] == [10.99]
