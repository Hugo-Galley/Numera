"""Règles métier 7 (marchands), 8 (vérification de compte), 10 (clôture = marquer) et seuils des alertes de budget.

Complète les tests de chaque domaine par ce qu'aucun ne vérifiait : l'effet des écritures ordinaires sur ces règles."""
from datetime import datetime

import pytest

from app.models.account import Account
from app.models.category import Category
from app.models.transaction import Transaction
from tests.clock import FROZEN_NOW

pytestmark = pytest.mark.usefixtures("frozen_clock")
MONTH = {"year": FROZEN_NOW.year, "month": FROZEN_NOW.month}
DAY = f"{FROZEN_NOW.year}-{FROZEN_NOW.month:02d}-0"


@pytest.fixture
def account(db_session):
    row = Account(name="Courant", type="courant", currency="EUR", active=True, last_verified_at=datetime(2026, 1, 1))
    db_session.add(row)
    db_session.commit()
    return row.id


def _add(client, account_id, day, type_, amount, merchant, **extra):
    response = client.post("/transactions", json={
        "account_id": account_id, "date": f"{DAY}{day}T00:00:00", "type": type_, "amount": amount, "merchant": merchant, **extra})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _ok(response):
    assert response.status_code in (200, 201, 204), response.text
    return response.json() if response.content else None


def test_renaming_or_deleting_a_merchant_keeps_the_bank_label(client, account, fresh_db):
    tx_id = _add(client, account, 2, "Sortie", 10, "CB CARREFOUR 12")
    merchant = _ok(client.post("/merchants/", json={"name": "Carrefour", "aliases": ["CB CARREFOUR 12"]}))["id"]
    _ok(client.put(f"/merchants/{merchant}", json={"name": "Carrefour Market"}))
    with fresh_db() as s:
        row = s.get(Transaction, tx_id)
        assert (row.merchant, row.merchant_id) == ("CB CARREFOUR 12", merchant)
    _ok(client.delete(f"/merchants/{merchant}"))
    with fresh_db() as s:
        row = s.get(Transaction, tx_id)
        assert (row.merchant, row.merchant_id) == ("CB CARREFOUR 12", None)


def test_editing_or_deleting_never_marks_an_account_as_verified(client, account, db_session, fresh_db):
    """Corriger ou supprimer n'est pas vérifier. (Une saisie, elle, remet à zéro le rappel du bandeau de vérification.)"""
    tx_id = _add(client, account, 2, "Sortie", 10, "CAFE")
    db_session.query(Account).filter_by(id=account).update({"last_verified_at": datetime(2026, 1, 1)})
    db_session.commit()
    _ok(client.patch(f"/transactions/{tx_id}", json={"amount": 12}))
    _ok(client.patch(f"/accounts/{account}", json={"name": "Courant 2"}))
    _ok(client.delete(f"/transactions/{tx_id}"))
    with fresh_db() as s:
        assert s.get(Account, account).last_verified_at == datetime(2026, 1, 1)


def test_a_closed_month_stays_editable_and_exceptional_stays_in_the_totals(client, account):
    _add(client, account, 1, "Solde Initial", 1000, "Solde Initial")
    _add(client, account, 2, "Entree", 2000, "SALAIRE")
    couch = _add(client, account, 3, "Sortie", 500, "CANAPE")
    _ok(client.post("/month-review/close", json=MONTH))

    def official():
        budget = _ok(client.get("/analytics/budget", params=MONTH))
        return budget["revenus_totaux"], budget["depenses_totales"], _ok(client.get(f"/accounts/{account}"))["balance"]

    _ok(client.patch(f"/transactions/{couch}", json={"is_exceptional": True}))
    assert official() == (2000, 500, 2500)
    assert _ok(client.get("/analytics/monthly-report", params=MONTH))["real_expenses_excl_exceptional"] == 0

    _ok(client.patch(f"/transactions/{couch}", json={"amount": 600}))  # clôturer marque, ne verrouille pas
    _add(client, account, 4, "Sortie", 50, "OUBLI")
    assert official() == (2000, 650, 2350)
    review = _ok(client.get("/month-review", params=MONTH))
    assert (review["closed"], review["modified_since_close"]) == (True, True)


@pytest.mark.parametrize(("spent", "alert"), [(84.9, None), (85, "budget-near"), (99.99, "budget-near"), (100, "budget-over"), (130, "budget-over")])
def test_budget_alert_threshold_and_amounts(client, db_session, account, spent, alert):
    category = Category(name="Courses", type="depense", monthly_limit=100.0)
    db_session.add(category)
    db_session.commit()
    _add(client, account, 2, "Sortie", spent, "MARCHE", category_id=category.id)

    actions = [a for a in _ok(client.get("/analytics/actions"))["actions"] if a["type"] == "budget"]

    assert [a["id"] for a in actions] == ([f"{alert}-{category.id}"] if alert else [])
    if alert:
        assert (actions[0]["metadata"]["spent"], actions[0]["metadata"]["limit"]) == (spent, 100)
        assert actions[0]["severity"] == ("high" if alert == "budget-over" else "medium")
