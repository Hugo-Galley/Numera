"""Modification d'une opération d'investissement : versement lié à un virement, champ obligatoire à `null`."""
from datetime import datetime

import pytest

from app.models.investment_transaction import InvestmentTransaction
from app.models.transaction import Transaction


@pytest.fixture
def linked_deposit(client):
    courant = client.post("/accounts", json={"name": "Courant", "type": "courant", "currency": "EUR"}).json()["id"]
    pea = client.post("/accounts", json={"name": "PEA", "type": "investissement", "currency": "EUR"}).json()["id"]
    sortie = client.post("/transactions", json={
        "account_id": courant, "date": "2026-11-03", "type": "Sortie", "amount": 100, "merchant": "VIR"}).json()["id"]
    deposit = client.post("/investment-transactions", json={
        "account_id": pea, "date": "2026-11-03", "type": "versement", "amount": 100}).json()["id"]
    assert client.post(f"/transactions/{sortie}/link/{deposit}", params={"type": "investment"}).status_code == 200
    return sortie, deposit


@pytest.mark.parametrize("new_type", ["retrait", "dividende", "frais"])
def test_retyping_a_linked_deposit_is_refused(client, fresh_db, linked_deposit, new_type):
    sortie, deposit = linked_deposit
    assert client.patch(f"/investment-transactions/{deposit}", json={"type": new_type}).status_code == 422
    with fresh_db() as s:
        assert s.get(InvestmentTransaction, deposit).type == "versement"
        tx = s.get(Transaction, sortie)
        assert (tx.is_transfer, tx.linked_investment_transaction_id) == (True, deposit)


def test_retyping_the_expense_side_of_a_linked_deposit_is_refused(client, fresh_db, linked_deposit):
    sortie, deposit = linked_deposit
    assert client.patch(f"/transactions/{sortie}", json={"type": "Entree"}).status_code == 422
    assert client.patch("/transactions/bulk", json={"ids": [sortie], "type": "Entree"}).status_code == 422
    with fresh_db() as s:
        assert s.get(Transaction, sortie).type == "Sortie"
        assert s.get(InvestmentTransaction, deposit).linked_transaction_id == sortie


def test_linked_deposit_stays_editable_and_can_be_retyped_once_unlinked(client, linked_deposit):
    sortie, deposit = linked_deposit
    assert client.patch(f"/investment-transactions/{deposit}", json={"type": "versement", "note": "ok"}).status_code == 200
    assert client.post(f"/transactions/{sortie}/unlink").status_code == 200
    assert client.patch(f"/investment-transactions/{deposit}", json={"type": "retrait"}).status_code == 200


@pytest.mark.parametrize("field", ["date", "type", "amount", "currency", "reinvested", "is_transfer", "is_transfer_ignored",
                                   "kept_as_cash"])
def test_null_on_a_required_field_is_refused(client, fresh_db, linked_deposit, field):
    _, deposit = linked_deposit
    resp = client.patch(f"/investment-transactions/{deposit}", json={field: None})
    assert resp.status_code == 422
    assert resp.json()["detail"][0]["loc"] == ["body", field]
    with fresh_db() as s:
        tx = s.get(InvestmentTransaction, deposit)
        assert (tx.date, tx.type, tx.amount, tx.currency) == (datetime(2026, 11, 3), "versement", 100, "EUR")
