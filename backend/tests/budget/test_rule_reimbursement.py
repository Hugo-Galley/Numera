"""Règle à plusieurs textes, règle « Remboursement », modification et application d'une seule règle."""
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
    """Noms sans rapport avec le rôle : seul le rôle compte (règle 14)."""
    received = Category(name="Rendu par les proches", type="revenu", role="remboursement")
    sent = Category(name="Rendu aux proches", type="depense", role="remboursement")
    db_session.add_all([received, sent])
    db_session.commit()
    return received, sent


def _tx(db, account, tx_type, merchant="VIR MARIE DUPONT", **kw):
    when = datetime(2026, 3, 10)
    tx = Transaction(account_id=account.id, date=when, month_label=month_label_from_date(when), type=tx_type,
                     merchant=merchant, amount=10.0, original_amount=10.0, currency="EUR", running_balance=0.0, **kw)
    db.add(tx)
    db.commit()
    return tx


def _rule(client, **body):
    response = client.post(URL, json={"patterns": ["MARIE DUPONT", "Dupont Marie"], **body})
    assert response.status_code == 201, response.json()
    return response.json()


def _apply(client, rule_id=None):
    response = client.post(f"{URL}{rule_id}/apply" if rule_id else f"{URL}apply-all")
    assert response.status_code == 200, response.json()
    return response.json()["modified_count"]


def _categories(fresh_db):
    with fresh_db() as s:
        return {t.id: t.category_id for t in s.query(Transaction)}


# --- Plusieurs textes ---

def test_any_text_of_the_rule_matches(client, db_session, fresh_db, account, cats):
    _rule(client, category_id=cats[1].id, merchant_name="Maman")
    a, b = _tx(db_session, account, "Sortie"), _tx(db_session, account, "Sortie", "dupont marie vir")
    other = _tx(db_session, account, "Sortie", "DUPONT PAUL")
    assert _apply(client) == 2
    assert _categories(fresh_db) == {a.id: cats[1].id, b.id: cats[1].id, other.id: None}


def test_texts_are_trimmed_and_deduplicated(client):
    assert _rule(client, patterns=[" Uber ", "UBER", "Uber Eats"])["patterns"] == ["Uber", "Uber Eats"]


@pytest.mark.parametrize("bad", [[], [" "], ["ok", ""], None, ["x" * 201]])
def test_a_rule_needs_at_least_one_text_and_no_empty_one(client, db_session, bad):
    assert client.post(URL, json={"patterns": bad}).status_code == 422
    assert db_session.query(CategorizationRule).count() == 0


# --- Remboursement ---

def test_reimbursement_rule_picks_the_category_from_the_direction(client, db_session, fresh_db, account, cats):
    _rule(client, is_reimbursement=True, merchant_name="Maman")
    received, sent = _tx(db_session, account, "Entree"), _tx(db_session, account, "Sortie")
    interest = _tx(db_session, account, "Interets")
    assert _apply(client) == 2
    assert _categories(fresh_db) == {received.id: cats[0].id, sent.id: cats[1].id, interest.id: None}


def test_csv_import_follows_a_reimbursement_rule(client, db_session, account, cats):
    _rule(client, is_reimbursement=True, merchant_name="Maman")
    lines = ["Date,Mois,Type,Commercant,Categorie,Montant,Solde Compte,Note",
             "01/01/2026 12:00,Janvier,Solde Initial,Dupont Marie,,100.00,,",
             "02/01/2026 12:00,Janvier,Entree,Dupont Marie,,25.00,,", "03/01/2026 12:00,Janvier,Sortie,Marie Dupont,,10.00,,"]
    response = client.post("/import/commit", data={"account_id": account.id, "create_missing_categories": False},
                           files={"file": ("r.csv", "\n".join(lines).encode(), "text/csv")})
    assert response.status_code == 200, response.json()
    rows = db_session.query(Transaction).order_by(Transaction.date).all()
    assert [t.category_id for t in rows] == [None, cats[0].id, cats[1].id]


def test_reimbursement_rule_ranks_like_a_directional_rule(client, db_session, fresh_db, account, cats):
    other = Category(name="Cadeaux", type="depense")
    db_session.add(other)
    db_session.commit()
    _rule(client, category_id=other.id)  # plus ancienne, mais générale
    _rule(client, is_reimbursement=True)
    tx = _tx(db_session, account, "Sortie")
    _apply(client)
    assert _categories(fresh_db) == {tx.id: cats[1].id}


def test_an_internal_transfer_only_gets_the_name(client, db_session, fresh_db, account, cats):
    _rule(client, is_reimbursement=True, merchant_name="Maman")
    tx = _tx(db_session, account, "Sortie", is_transfer=True)
    assert _apply(client) == 1
    with fresh_db() as s:
        row = s.get(Transaction, tx.id)
        assert (row.category_id, row.merchant_obj.name) == (None, "Maman")


def test_missing_reimbursement_categories_are_created_once(client, db_session):
    _rule(client, is_reimbursement=True)
    _rule(client, patterns=["THOMAS"], is_reimbursement=True)
    assert [(c.type, c.role) for c in db_session.query(Category).order_by(Category.type)] == [
        ("depense", "remboursement"), ("revenu", "remboursement")]


def test_an_archived_reimbursement_category_is_reused_not_duplicated(client, db_session, fresh_db, cats):
    cats[0].archived = True
    db_session.commit()
    _rule(client, is_reimbursement=True)
    with fresh_db() as s:
        assert [c.archived for c in s.query(Category)] == [False, False]


def test_a_category_archived_later_leaves_the_operation_uncategorized(client, db_session, fresh_db, account, cats):
    _rule(client, is_reimbursement=True)
    cats[1].archived = True
    db_session.commit()
    tx = _tx(db_session, account, "Sortie")
    assert _apply(client) == 0
    assert _categories(fresh_db) == {tx.id: None}


@pytest.mark.parametrize("extra", [{"direction": "Entree"}, {"transaction_type": "Sortie"}, {"category_id": 1}])
def test_a_reimbursement_rule_refuses_a_category_a_direction_or_a_type(client, db_session, extra, cats):
    response = client.post(URL, json={"patterns": ["x"], "is_reimbursement": True, **extra})
    assert response.status_code == 422
    assert db_session.query(CategorizationRule).count() == 0


# --- Modification ---

def test_every_field_of_a_rule_can_be_changed(client, fresh_db, cats):
    rule = _rule(client, category_id=cats[0].id, direction="Entree", merchant_name="Maman")
    body = {"patterns": ["THOMAS"], "category_id": cats[1].id, "direction": "Sortie", "transaction_type": "Sortie",
            "merchant_name": "Thomas", "priority": 4, "is_reimbursement": False}
    assert client.patch(f"{URL}{rule['id']}", json=body).json() == {"id": rule["id"], **body}
    with fresh_db() as s:
        saved = s.get(CategorizationRule, rule["id"])
        assert {k: getattr(saved, k) for k in body} == body


def test_a_rule_becomes_a_reimbursement_then_a_plain_rule_again(client, cats):
    rule = _rule(client, category_id=cats[0].id, direction="Entree", transaction_type="Entree")
    url = f"{URL}{rule['id']}"
    changed = client.patch(url, json={"is_reimbursement": True}).json()
    assert (changed["category_id"], changed["direction"], changed["transaction_type"]) == (None, None, None)
    assert client.patch(url, json={"category_id": cats[0].id}).status_code == 422
    back = client.patch(url, json={"is_reimbursement": False, "category_id": cats[0].id}).json()
    assert (back["is_reimbursement"], back["category_id"]) == (False, cats[0].id)


def test_changing_the_category_never_reclassifies_the_past(client, db_session, fresh_db, account, cats):
    rule = _rule(client, category_id=cats[0].id)
    tx = _tx(db_session, account, "Entree")
    _apply(client)
    client.patch(f"{URL}{rule['id']}", json={"category_id": cats[1].id})
    assert _apply(client) == 0
    assert _categories(fresh_db) == {tx.id: cats[0].id}


def _names(fresh_db):
    with fresh_db() as s:
        return sorted(m.name for m in s.query(Merchant)), {t.merchant: t.merchant_obj.name for t in s.query(Transaction)}


def test_renaming_follows_on_past_operations(client, db_session, fresh_db, account):
    rule = _rule(client, merchant_name="Maman")
    _tx(db_session, account, "Entree")
    _apply(client)
    assert client.patch(f"{URL}{rule['id']}", json={"merchant_name": " Anne "}).json()["merchant_name"] == "Anne"
    assert _names(fresh_db) == (["Anne"], {"VIR MARIE DUPONT": "Anne"})


@pytest.mark.parametrize("shared_by_a_rule", [True, False])
def test_an_ambiguous_rename_leaves_the_past_alone(client, db_session, fresh_db, account, shared_by_a_rule):
    rule = _rule(client, merchant_name="Maman")
    _tx(db_session, account, "Entree")
    _apply(client)
    if shared_by_a_rule:
        _rule(client, patterns=["AUTRE"], merchant_name="Maman")
    else:
        db_session.add(Merchant(name="Anne"))
        db_session.commit()
    client.patch(f"{URL}{rule['id']}", json={"merchant_name": "Anne"})
    assert _names(fresh_db)[1] == {"VIR MARIE DUPONT": "Maman"}
    assert _apply(client, rule["id"]) == 1
    assert _names(fresh_db)[1] == {"VIR MARIE DUPONT": "Anne"}


# --- Appliquer une seule règle ---

def test_applying_one_rule_leaves_what_another_rule_would_take(client, db_session, fresh_db, account, cats):
    _rule(client, patterns=["VIR"], category_id=cats[0].id, priority=5)
    mine = _rule(client, category_id=cats[1].id)
    taken, free = _tx(db_session, account, "Sortie"), _tx(db_session, account, "Sortie", "MARIE DUPONT")
    assert _apply(client, mine["id"]) == 1
    assert _categories(fresh_db) == {taken.id: None, free.id: cats[1].id}
    assert client.post(f"{URL}999/apply").status_code == 404
