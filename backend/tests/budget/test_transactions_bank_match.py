"""Saisie manuelle d'une opération déjà reçue de la banque : détection, fusion, séparation, doublon possible."""
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.models.category import Category
from app.models.transaction import Transaction
from tests.clock import FROZEN_NOW
from tests.comptes.banking_fakes import make_account

pytestmark = pytest.mark.usefixtures("frozen_clock")
DAY = FROZEN_NOW.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=3)


def _tx(db, account_id, merchant, amount=42.5, days=0, external_ref=None, **extra):
    tx = Transaction(account_id=account_id, date=DAY + timedelta(days=days), month_label="x", type="Sortie",
                     merchant=merchant, original_merchant=merchant, amount=amount, currency="EUR",
                     original_amount=amount, running_balance=0.0, external_ref=external_ref, **extra)
    db.add(tx)
    db.commit()
    return tx


def _match(client, account_id, merchant="Courses", days=-1, amount=42.5):
    return client.get("/transactions/bank-match", params={
        "account_id": account_id, "date": (DAY + timedelta(days=days)).isoformat(), "type": "Sortie",
        "amount": amount, "merchant": merchant}).json()


def _create(client, account_id, **extra):
    return client.post("/transactions", json={
        "account_id": account_id, "date": (DAY - timedelta(days=1)).isoformat(), "type": "Sortie",
        "merchant": "Courses", "amount": 42.5, "currency": "EUR", **extra})


def _count(db, account_id):
    return db.query(Transaction).filter_by(account_id=account_id).count()


def test_bank_match_is_sure_doubt_or_none(client: TestClient, db_session):
    account = make_account(db_session)
    bank = _tx(db_session, account.id, "CB CARREFOUR", external_ref="r1")

    sure = _match(client, account.id)
    assert (sure["confidence"], sure["candidate"]["id"]) == ("sure", bank.id)
    assert _match(client, account.id, days=-4)["confidence"] == "doubt"
    assert _match(client, account.id, merchant="Carrefour", days=-4)["confidence"] == "sure"
    assert _match(client, account.id, amount=42.49) == {"confidence": "none", "candidate": None}


def test_merged_or_manual_lines_are_never_proposed(client: TestClient, db_session):
    account = make_account(db_session)
    _tx(db_session, account.id, "Saisie")
    _tx(db_session, account.id, "Fusionnée", external_ref="r0", bank_merge={"merchant": "X"})
    assert _match(client, account.id)["confidence"] == "none"


def test_create_with_merge_into_completes_the_bank_line(client: TestClient, db_session, fresh_db):
    account = make_account(db_session)
    food = Category(name="Alimentation", type="depense")
    db_session.add(food)
    db_session.commit()
    bank = _tx(db_session, account.id, "CB CARREFOUR", external_ref="r1")

    response = _create(client, account.id, category_id=food.id, note="marché", merge_into_id=bank.id)

    assert response.status_code == 201
    assert response.json()["id"] == bank.id
    with fresh_db() as s:
        assert _count(s, account.id) == 1
        row = s.get(Transaction, bank.id)
        assert (row.merchant, row.category_id, row.note, row.date) == ("Courses", food.id, "marché",
                                                                       DAY - timedelta(days=1))
        assert (row.external_ref, row.original_merchant, row.bank_merge["merchant"]) == ("r1", "CB CARREFOUR",
                                                                                         "CB CARREFOUR")
        assert row.running_balance == -42.5


@pytest.mark.parametrize("kind", ["manual", "other_amount", "already_merged"])
def test_merge_into_a_line_that_is_not_a_matching_bank_line_is_refused(client: TestClient, db_session, fresh_db, kind):
    account = make_account(db_session)
    target = {
        "manual": lambda: _tx(db_session, account.id, "Saisie"),
        "other_amount": lambda: _tx(db_session, account.id, "CB", amount=10.0, external_ref="r1"),
        "already_merged": lambda: _tx(db_session, account.id, "CB", external_ref="r1", bank_merge={"merchant": "X"}),
    }[kind]()

    response = _create(client, account.id, merge_into_id=target.id)

    assert response.status_code == 422
    with fresh_db() as s:
        assert _count(s, account.id) == 1
        assert s.get(Transaction, target.id).merchant == target.merchant


def test_create_with_ignore_bank_match_marks_the_new_line(client: TestClient, db_session, fresh_db):
    account = make_account(db_session)
    response = _create(client, account.id, ignore_bank_match=True)
    with fresh_db() as s:
        assert s.get(Transaction, response.json()["id"]).bank_match_ignored is True


def test_unmerge_route_restores_the_bank_line(client: TestClient, db_session, fresh_db):
    account = make_account(db_session)
    bank = _tx(db_session, account.id, "CB CARREFOUR", external_ref="r1")
    _create(client, account.id, merge_into_id=bank.id)

    response = client.post(f"/transactions/{bank.id}/unmerge")

    assert response.status_code == 200
    assert (response.json()["merchant"], response.json()["external_ref"]) == ("CB CARREFOUR", "r1")
    with fresh_db() as s:
        assert _count(s, account.id) == 2
        assert s.get(Transaction, bank.id).external_ref is None


def test_possible_duplicate_routes(client: TestClient, db_session, fresh_db):
    account = make_account(db_session)
    manual = _tx(db_session, account.id, "Café", amount=2.5)
    other = _tx(db_session, account.id, "Café", amount=2.5)
    bank = _tx(db_session, account.id, "CB CAFE", amount=2.5, external_ref="r1", possible_duplicate_of_id=manual.id)
    bank2 = _tx(db_session, account.id, "CB CAFE", amount=2.5, external_ref="r2", possible_duplicate_of_id=other.id)

    assert client.post(f"/transactions/{bank.id}/keep-both").status_code == 204
    merged = client.post(f"/transactions/{bank2.id}/merge-duplicate")

    assert (merged.status_code, merged.json()["id"]) == (200, other.id)
    with fresh_db() as s:
        assert _count(s, account.id) == 3
        assert s.get(Transaction, manual.id).bank_match_ignored is True
        assert s.get(Transaction, bank.id).possible_duplicate_of_id is None
        assert s.get(Transaction, other.id).external_ref == "r2"
