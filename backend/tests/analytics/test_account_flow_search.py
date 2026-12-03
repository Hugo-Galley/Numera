"""`/analytics/account-flow-summary?search=` : dépense moyenne des lignes trouvées par la recherche texte,
calculée par le backend sur tout l'historique (la liste du frontend est paginée)."""
from datetime import datetime

import pytest

from app.models.account import Account
from app.models.category import Category
from app.models.transaction import Transaction


def _tx(account_id, merchant, amount, type_="Sortie", category_id=None, note=None, is_transfer=False, day=5):
    return Transaction(
        account_id=account_id, date=datetime(2026, 3, day), month_label="Mars", type=type_, merchant=merchant,
        amount=amount, original_amount=amount, currency="EUR", running_balance=0.0, category_id=category_id,
        note=note, is_transfer=is_transfer,
    )


@pytest.fixture()
def account(db_session):
    acc = Account(name="Courant", type="courant", currency="EUR", active=True)
    food = Category(name="Courses", type="depense")
    db_session.add_all([acc, food])
    db_session.commit()
    db_session.add_all([
        _tx(acc.id, "Carrefour Market", 30.0),
        _tx(acc.id, "CARREFOUR City", 50.0),
        _tx(acc.id, "Lidl", 100.0, category_id=food.id),            # trouvée par sa catégorie « Courses »
        _tx(acc.id, "Boulangerie", 4.0, note="pain carrefour"),     # trouvée par sa note
        _tx(acc.id, "Carrefour remboursement", 999.0, type_="Entree"),  # pas une dépense
        _tx(acc.id, "Virement Carrefour", 500.0, is_transfer=True),   # virement interne exclu
    ])
    db_session.commit()
    return acc


def test_search_average_covers_merchant_note_and_category(client, account):
    data = client.get("/analytics/account-flow-summary", params={"account_id": account.id, "search": "carrefour"}).json()
    # Sorties trouvées hors virement : 30, 50 et 4 → 84 / 3 = 28
    assert data["avg_expense"] == 28.0

    data = client.get("/analytics/account-flow-summary", params={"account_id": account.id, "search": "courses"}).json()
    assert data["avg_expense"] == 100.0


def test_search_without_match_averages_zero(client, account):
    data = client.get("/analytics/account-flow-summary", params={"account_id": account.id, "search": "zzz"}).json()
    assert data["avg_expense"] == 0.0


def test_no_search_keeps_the_average_of_all_expenses(client, account):
    data = client.get("/analytics/account-flow-summary", params={"account_id": account.id}).json()
    # 30 + 50 + 100 + 4 = 184 / 4 = 46
    assert data["avg_expense"] == 46.0
