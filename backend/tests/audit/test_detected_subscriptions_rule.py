"""Centre d'Actions : « c'est un abonnement ? » pour chaque dépense récurrente repérée."""
from datetime import datetime

import pytest

from app.models.transaction import Transaction
from tests.comptes.banking_fakes import make_account

pytestmark = pytest.mark.usefixtures("frozen_clock")


def _questions(client, language="fr"):
    actions = client.get("/analytics/actions", headers={"Accept-Language": language}).json()["actions"]
    return [a for a in actions if a["action_type"] == "modal_detected_subscription"]


@pytest.fixture
def account(db_session):
    account = make_account(db_session)
    for month in (9, 10, 11):
        _pay(db_session, account, month)
    return account


def _pay(db, account, month, amount=13.49, day=5):
    db.add(Transaction(account_id=account.id, date=datetime(2026, month, day), month_label="x", type="Sortie",
                       merchant="Netflix", amount=amount, original_amount=amount, currency="EUR", running_balance=0.0))
    db.commit()


def test_the_question_names_the_price_and_the_rhythm(client, account):
    [action] = _questions(client)
    assert action["title"].replace("\xa0", " ").replace("\u202f", " ") == "Netflix, 13,49 € tous les mois : c'est un abonnement ?"
    assert (action["type"], action["severity"], action["samples"]) == ("subscription", "low", [])
    assert action["id"] == f"subscription-question-{action['metadata']['key']}"
    assert (action["metadata"]["account_id"], action["metadata"]["frequency"]) == (account.id, "monthly")


@pytest.mark.parametrize(("language", "text"), [("en", "every month"), ("es", "todos los meses")])
def test_the_question_follows_the_language(client, account, language, text):
    assert text in _questions(client, language)[0]["title"]


def test_a_varying_amount_is_said(client, db_session):
    account = make_account(db_session)
    for month, amount in ((9, 60.0), (10, 72.0), (11, 61.0)):
        _pay(db_session, account, month, amount)
    assert "environ 61,00" in _questions(client)[0]["title"]


def test_same_source_as_the_subscriptions_page(client, account):
    listed = client.get("/analytics/subscriptions").json()["subscriptions"]
    [action] = _questions(client)
    assert [s["detected"] for s in listed] == [action["metadata"]]


@pytest.mark.parametrize("answer", ["subscription", "recurring", "no"])
def test_an_answer_removes_the_question(client, account, answer):
    [action] = _questions(client)
    body = {"account_id": account.id, "key": action["metadata"]["key"], "answer": answer}
    assert client.post("/recurring-transactions/detected/answer", json=body).status_code == 200
    assert _questions(client) == []


def test_a_hidden_question_stays_hidden_after_the_next_payment(client, db_session, account, frozen_clock):
    [action] = _questions(client)
    client.post("/analytics/actions/dismiss", json={"id": action["id"]})
    frozen_clock.move_to(datetime(2026, 12, 8, 10))
    _pay(db_session, account, 12)
    assert _questions(client) == []
