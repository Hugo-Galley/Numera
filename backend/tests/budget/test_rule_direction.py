"""Sens d'une règle de catégorisation : entrées seulement, sorties seulement, ou les deux (`direction` vide)."""
from datetime import datetime

import pytest

from app.domain.finance import month_label_from_date
from app.models.account import Account
from app.models.categorization_rule import CategorizationRule
from app.models.category import Category
from app.models.merchant import Merchant
from app.models.transaction import Transaction

URL = "/categorization-rules/"


@pytest.fixture
def account(db_session):
    acc = Account(name="Courant", type="courant", currency="EUR", active=True)
    db_session.add(acc)
    db_session.commit()
    return acc


@pytest.fixture
def cats(db_session):
    received, sent = Category(name="Remboursement reçu", type="revenu", role="remboursement"), Category(name="Remboursement émis", type="depense", role="remboursement")
    db_session.add_all([received, sent])
    db_session.commit()
    return received, sent


def _tx(db, account, tx_type, merchant="REMBOURSEMENT PAUL", **kw):
    when = datetime(2026, 3, 10)
    tx = Transaction(account_id=account.id, date=when, month_label=month_label_from_date(when), type=tx_type,
                     merchant=merchant, amount=10.0, original_amount=10.0, currency="EUR", running_balance=0.0, **kw)
    db.add(tx)
    db.commit()
    return tx


def _rule(client, **body):
    response = client.post(URL, json={"patterns": ["remboursement"], **body})
    assert response.status_code == 201, response.json()
    return response.json()


def _apply(client):
    response = client.post(f"{URL}apply-all")
    assert response.status_code == 200
    return response.json()["modified_count"]


# --- Contrat de la route ---

def test_two_rules_with_the_same_pattern_and_opposite_directions_coexist(client, cats):
    _rule(client, category_id=cats[0].id, direction="Entree")
    _rule(client, category_id=cats[1].id, direction="Sortie")
    assert {(r["patterns"][0], r["direction"]) for r in client.get(URL).json()} == {
        ("remboursement", "Entree"), ("remboursement", "Sortie")}


def test_direction_defaults_to_both_and_can_be_changed_then_cleared(client, fresh_db):
    rule = _rule(client)
    assert rule["direction"] is None
    for value in ("Sortie", None):
        response = client.patch(f"{URL}{rule['id']}", json={"direction": value})
        assert response.status_code == 200
        with fresh_db() as s:
            assert s.get(CategorizationRule, rule["id"]).direction == value


@pytest.mark.parametrize("bad", ["foo", "", "Interets", "Solde Initial"])
def test_direction_rejects_anything_but_in_or_out(client, db_session, bad):
    assert client.post(URL, json={"patterns": ["kfc"], "direction": bad}).status_code == 422
    assert db_session.query(CategorizationRule).count() == 0


# --- Application à tout l'historique ---

def test_apply_all_follows_the_direction(client, fresh_db, db_session, account, cats):
    received, sent = cats
    _rule(client, category_id=received.id, direction="Entree")
    _rule(client, category_id=sent.id, direction="Sortie")
    expected = {_tx(db_session, account, "Entree").id: received.id,
                _tx(db_session, account, "Interets").id: received.id,  # de l'argent reçu : une entrée
                _tx(db_session, account, "Sortie").id: sent.id}
    assert _apply(client) == 3
    with fresh_db() as s:
        assert {tx.id: tx.category_id for tx in s.query(Transaction)} == expected


def test_rule_of_the_other_direction_does_not_stop_the_search(client, db_session, account, cats):
    received, sent = cats
    _rule(client, category_id=received.id, direction="Entree", priority=10)
    _rule(client, category_id=sent.id, priority=1)
    tx = _tx(db_session, account, "Sortie")
    _apply(client)
    db_session.refresh(tx)
    assert tx.category_id == sent.id


def test_at_equal_priority_the_directional_rule_wins_over_the_older_general_one(client, db_session, account, cats):
    received, sent = cats
    _rule(client, category_id=sent.id)
    _rule(client, category_id=received.id, direction="Entree")
    tx = _tx(db_session, account, "Entree")
    _apply(client)
    db_session.refresh(tx)
    assert tx.category_id == received.id


def test_a_higher_priority_general_rule_still_wins(client, db_session, account, cats):
    received, sent = cats
    _rule(client, category_id=sent.id, priority=5)
    _rule(client, category_id=received.id, direction="Entree")
    tx = _tx(db_session, account, "Entree")
    _apply(client)
    db_session.refresh(tx)
    assert tx.category_id == sent.id


@pytest.mark.parametrize("original_type", [None, "Sortie"])  # saisie à la main, ligne importée
def test_reapplying_tests_the_original_direction_after_a_rule_changed_the_type(
        client, db_session, account, original_type):
    _rule(client, direction="Sortie", transaction_type="Entree", merchant_name="Paul")
    _rule(client, direction="Entree", merchant_name="Autre")
    tx = _tx(db_session, account, "Sortie", original_type=original_type)
    assert _apply(client) == 1
    assert _apply(client) == 0  # devenue une entrée, elle ne passe pas à l'autre règle
    db_session.refresh(tx)
    assert (tx.type, tx.merchant_obj.name) == ("Entree", "Paul")


def test_a_type_corrected_by_hand_is_the_direction_that_counts(client, db_session, account, cats):
    """Relevé aux montants non signés : lu en entrée, corrigé en sortie par l'utilisateur."""
    received, sent = cats
    _rule(client, category_id=received.id, direction="Entree")
    _rule(client, category_id=sent.id, direction="Sortie")
    tx = _tx(db_session, account, "Sortie", original_type="Entree")
    _apply(client)
    db_session.refresh(tx)
    assert tx.category_id == sent.id


# --- Import CSV ---

def _import(client, account, *lines):
    content = "\n".join(["Date,Mois,Type,Commercant,Categorie,Montant,Solde Compte,Note", *lines])
    response = client.post("/import/commit", data={"account_id": account.id, "create_missing_categories": False},
                           files={"file": ("r.csv", content.encode(), "text/csv")})
    assert response.status_code == 200, response.json()


def test_csv_import_follows_the_direction(client, db_session, account, cats):
    received, sent = cats
    _rule(client, category_id=received.id, direction="Entree")
    _rule(client, category_id=sent.id, direction="Sortie")
    _import(client, account,
            "01/01/2026 12:00,Janvier,Entree,Remboursement Paul,,25.00,,",
            "02/01/2026 12:00,Janvier,Sortie,Remboursement Paul,,10.00,,",
            "03/01/2026 12:00,Janvier,Interets,Remboursement Paul,,1.00,,")
    rows = db_session.query(Transaction).order_by(Transaction.date).all()
    assert [(t.type, t.category_id) for t in rows] == [
        ("Entree", received.id), ("Sortie", sent.id), ("Interets", received.id)]


def test_csv_import_then_apply_all_changes_nothing_after_a_forced_type(client, db_session, account):
    _rule(client, direction="Sortie", transaction_type="Entree", merchant_name="Paul")
    _rule(client, direction="Entree", merchant_name="Autre")
    _import(client, account, "02/01/2026 12:00,Janvier,Sortie,Remboursement Paul,,10.00,,")
    assert _apply(client) == 0
    assert db_session.query(Transaction).one().type == "Entree"
    assert [m.name for m in db_session.query(Merchant)] == ["Paul"]


def test_directional_rule_never_touches_an_imported_initial_balance(client, db_session, account, cats):
    _rule(client, category_id=cats[0].id, direction="Entree")
    _rule(client, category_id=cats[1].id, direction="Sortie")
    _import(client, account, "01/01/2026 12:00,Janvier,Solde Initial,Remboursement,,100.00,,")
    tx = db_session.query(Transaction).one()
    assert (tx.type, tx.category_id) == ("Solde Initial", None)
