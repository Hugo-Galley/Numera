"""Règles de saisie d'une transaction (création, modification, lot) : virement lié, Solde Initial, exceptionnel,
montant nul, champ obligatoire à `null`. Un refus n'écrit rien et laisse les soldes justes."""
from datetime import datetime

import pytest

from app.models.categorization_rule import CategorizationRule
from app.models.transaction import Transaction


def _account(client, name="Courant", type_="courant", currency="EUR"):
    resp = client.post("/accounts", json={"name": name, "type": type_, "currency": currency})
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


def _post(client, account_id, day, type_, amount, **extra):
    return client.post("/transactions", json={
        "account_id": account_id, "date": day, "type": type_, "amount": amount, "merchant": "X", **extra})


def _tx(client, account_id, day, type_, amount, **extra):
    resp = _post(client, account_id, day, type_, amount, **extra)
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


def _stored(db, account_id, day, type_, amount, **extra):
    """Ligne écrite directement en base : ancienne donnée que la saisie refuserait aujourd'hui."""
    tx = Transaction(account_id=account_id, date=day, month_label="Octobre", type=type_, merchant="X", amount=amount,
                     original_amount=amount, currency="EUR", running_balance=0.0, **extra)
    db.add(tx)
    db.commit()
    return tx.id


def _balance(client, account_id):
    return client.get(f"/accounts/{account_id}").json()["balance"]


# ── Virement : une jambe liée garde son type ──────────────────────────────────

@pytest.fixture
def transfer(client):
    source, dest = _account(client, "Courant"), _account(client, "Livret", "epargne")
    sortie, entree = _tx(client, source, "2026-11-03", "Sortie", 100), _tx(client, dest, "2026-11-03", "Entree", 100)
    assert client.post(f"/transactions/{sortie}/link/{entree}").status_code == 200
    return {"source": source, "dest": dest, "sortie": sortie, "entree": entree}


@pytest.mark.parametrize(("leg", "new_type"), [("sortie", "Entree"), ("entree", "Sortie"), ("entree", "Interets")])
@pytest.mark.parametrize("bulk", [False, True])
def test_retyping_a_transfer_leg_is_refused(client, fresh_db, transfer, leg, new_type, bulk):
    tx_id = transfer[leg]
    if bulk:
        resp = client.patch("/transactions/bulk", json={"ids": [tx_id], "type": new_type})
    else:
        resp = client.patch(f"/transactions/{tx_id}", json={"type": new_type})

    assert resp.status_code == 422
    with fresh_db() as s:
        sortie, entree = s.get(Transaction, transfer["sortie"]), s.get(Transaction, transfer["entree"])
        assert (sortie.type, entree.type) == ("Sortie", "Entree")
        assert (sortie.linked_transaction_id, entree.linked_transaction_id) == (entree.id, sortie.id)
    assert (_balance(client, transfer["source"]), _balance(client, transfer["dest"])) == (-100, 100)


def test_bulk_retype_with_one_transfer_leg_changes_no_row(client, fresh_db, transfer):
    free = _tx(client, transfer["source"], "2026-11-04", "Sortie", 10)
    assert client.patch("/transactions/bulk", json={"ids": [free, transfer["sortie"]], "type": "Entree"}).status_code == 422
    with fresh_db() as s:
        assert s.get(Transaction, free).type == "Sortie"


def test_transfer_leg_keeps_its_other_fields_editable_and_can_be_retyped_once_unlinked(client, transfer):
    sortie = transfer["sortie"]
    # Le formulaire renvoie toujours le type : inchangé, il ne bloque rien
    assert client.patch(f"/transactions/{sortie}", json={"type": "Sortie", "note": "ok"}).status_code == 200
    assert client.patch("/transactions/bulk", json={"ids": [sortie], "type": "Sortie"}).status_code == 204
    assert client.post(f"/transactions/{sortie}/unlink").status_code == 200
    assert client.patch(f"/transactions/{sortie}", json={"type": "Entree"}).status_code == 200
    assert _balance(client, transfer["source"]) == 100


# ── Aucune ligne avant le Solde Initial ───────────────────────────────────────

@pytest.fixture
def opened(client):
    account_id = _account(client)
    _tx(client, account_id, "2026-11-02T08:00:00", "Solde Initial", 100)
    return account_id


def test_transaction_before_the_initial_balance_is_refused(client, fresh_db, opened):
    assert _post(client, opened, "2026-10-01", "Sortie", 30).status_code == 422
    with fresh_db() as s:
        assert s.query(Transaction).count() == 1


def test_transaction_moved_before_the_initial_balance_is_refused(client, fresh_db, opened):
    tx_id = _tx(client, opened, "2026-11-05", "Sortie", 30)
    assert client.patch(f"/transactions/{tx_id}", json={"date": "2026-10-01"}).status_code == 422
    with fresh_db() as s:
        assert s.get(Transaction, tx_id).date == datetime(2026, 11, 5)
    assert _balance(client, opened) == 70


def test_transaction_at_the_same_instant_counts_only_after_the_initial_balance(client):
    """À date égale, l'ordre du solde est celui des id : seule une ligne écrasée par le Solde Initial est refusée."""
    account_id = _account(client)
    older = _tx(client, account_id, "2026-11-05", "Sortie", 30)
    _tx(client, account_id, "2026-11-02", "Solde Initial", 100)
    assert _post(client, account_id, "2026-11-02", "Sortie", 10).status_code == 201
    assert client.patch(f"/transactions/{older}", json={"date": "2026-11-02"}).status_code == 422
    assert _balance(client, account_id) == 60


def test_old_row_before_the_initial_balance_stays_editable(client, db_session, opened):
    tx_id = _stored(db_session, opened, datetime(2026, 10, 1), "Sortie", 30)
    assert client.patch(f"/transactions/{tx_id}", json={"date": "2026-10-01T00:00:00", "note": "vu"}).status_code == 200
    assert client.patch(f"/transactions/{tx_id}", json={"date": "2026-11-03"}).status_code == 200
    assert _balance(client, opened) == 70


def test_completing_a_bank_line_before_the_initial_balance_is_refused(client, db_session, fresh_db, opened):
    bank = _stored(db_session, opened, datetime(2026, 11, 3), "Sortie", 30, external_ref="ref-1")
    assert _post(client, opened, "2026-11-01", "Sortie", 30, merge_into_id=bank).status_code == 422
    with fresh_db() as s:
        assert s.get(Transaction, bank).date == datetime(2026, 11, 3)


def test_transfer_counterpart_before_the_initial_balance_is_refused(client, fresh_db, opened):
    source = _account(client, "Joint")
    sortie = _tx(client, source, "2026-10-01", "Sortie", 30)
    assert client.post(f"/transactions/{sortie}/transfer-counterpart", json={"account_id": opened}).status_code == 422
    with fresh_db() as s:
        assert s.get(Transaction, sortie).is_transfer is False
        assert s.query(Transaction).filter(Transaction.account_id == opened).count() == 1


# ── « Exceptionnelle » : une Sortie seulement ─────────────────────────────────

@pytest.mark.parametrize("bulk", [False, True])
def test_exceptional_expense_retyped_is_no_longer_exceptional(client, fresh_db, bulk):
    account_id = _account(client)
    tx_id = _tx(client, account_id, "2026-11-03", "Sortie", 15, is_exceptional=True)
    if bulk:
        assert client.patch("/transactions/bulk", json={"ids": [tx_id], "type": "Entree"}).status_code == 204
    else:
        assert client.patch(f"/transactions/{tx_id}", json={"type": "Entree"}).status_code == 200
    with fresh_db() as s:
        assert s.get(Transaction, tx_id).is_exceptional is False
    assert _balance(client, account_id) == 15


def test_income_cannot_be_marked_exceptional(client, fresh_db):
    tx_id = _tx(client, _account(client), "2026-11-03", "Entree", 15)
    assert client.patch(f"/transactions/{tx_id}", json={"is_exceptional": True}).status_code == 200
    with fresh_db() as s:
        assert s.get(Transaction, tx_id).is_exceptional is False


def test_categorization_rule_retyping_an_exceptional_expense_clears_the_mark(client, db_session, fresh_db):
    tx_id = _tx(client, _account(client), "2026-11-03", "Sortie", 15, is_exceptional=True)
    db_session.add(CategorizationRule(patterns=["x"], transaction_type="Entree", priority=1))
    db_session.commit()
    assert client.post("/categorization-rules/apply-all").status_code == 200
    with fresh_db() as s:
        tx = s.get(Transaction, tx_id)
        assert (tx.type, tx.is_exceptional) == ("Entree", False)


# ── Montant nul : réservé au Solde Initial ────────────────────────────────────

@pytest.mark.parametrize("type_", ["Sortie", "Entree", "Interets"])
def test_zero_amount_is_refused_on_creation(client, fresh_db, type_):
    assert _post(client, _account(client), "2026-11-02", type_, 0).status_code == 422
    with fresh_db() as s:
        assert s.query(Transaction).count() == 0


def test_zero_amount_is_refused_on_update(client, fresh_db):
    account_id = _account(client)
    tx_id = _tx(client, account_id, "2026-11-02", "Sortie", 12)
    assert client.patch(f"/transactions/{tx_id}", json={"amount": 0}).status_code == 422
    with fresh_db() as s:
        assert s.get(Transaction, tx_id).amount == 12
    assert _balance(client, account_id) == -12


def test_zero_initial_balance_is_accepted_but_cannot_become_an_expense(client, fresh_db):
    tx_id = _tx(client, _account(client), "2026-11-02", "Solde Initial", 0)
    assert client.patch(f"/transactions/{tx_id}", json={"amount": 0}).status_code == 200
    assert client.patch(f"/transactions/{tx_id}", json={"type": "Sortie"}).status_code == 422
    with fresh_db() as s:
        assert s.get(Transaction, tx_id).type == "Solde Initial"


def test_old_zero_row_stays_readable_and_can_be_categorized(client, db_session):
    account_id = _account(client)
    tx_id = _stored(db_session, account_id, datetime(2026, 10, 1), "Sortie", 0.0)
    assert [t["amount"] for t in client.get("/transactions", params={"account_id": account_id}).json()] == [0]
    assert client.patch(f"/transactions/{tx_id}", json={"note": "gratuit"}).status_code == 200


# ── Champ obligatoire à `null` ────────────────────────────────────────────────

@pytest.mark.parametrize("field", ["date", "type", "merchant", "amount", "currency", "is_recurring", "is_transfer_ignored"])
def test_null_on_a_required_field_is_refused(client, fresh_db, field):
    account_id = _account(client)
    tx_id = _tx(client, account_id, "2026-11-02", "Sortie", 12)
    resp = client.patch(f"/transactions/{tx_id}", json={field: None})
    assert resp.status_code == 422
    assert resp.json()["detail"][0]["loc"] == ["body", field]
    with fresh_db() as s:
        tx = s.get(Transaction, tx_id)
        assert (tx.date, tx.type, tx.merchant, tx.amount, tx.currency) == (datetime(2026, 11, 2), "Sortie", "X", 12, "EUR")
