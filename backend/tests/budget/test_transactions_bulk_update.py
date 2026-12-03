"""`PATCH /transactions/bulk` : catégorie, marchand et récurrence posés sur toutes les lignes, commit relu en session neuve."""
from datetime import datetime

from fastapi.testclient import TestClient

from app.domain.finance import month_label_from_date
from app.models.account import Account
from app.models.category import Category
from app.models.transaction import Transaction


def test_bulk_update_sets_category_merchant_and_recurring_on_every_row(client: TestClient, db_session, fresh_db):
    account = Account(name="Test Account", type="courant", currency="EUR", active=True)
    old, new = Category(name="Cat 1", type="depense"), Category(name="Cat 2", type="depense")
    db_session.add_all([account, old, new])
    db_session.commit()
    rows = []
    for day, merchant, amount in ((1, "M1", 10.0), (2, "M2", 20.0)):
        date = datetime(2026, 6, day)
        rows.append(Transaction(account_id=account.id, date=date, month_label=month_label_from_date(date),
                                type="Sortie", merchant=merchant, amount=amount, original_amount=amount,
                                currency="EUR", category_id=old.id, running_balance=0.0))
    untouched = Transaction(account_id=account.id, date=datetime(2026, 6, 3), month_label="Juin", type="Sortie",
                            merchant="M3", amount=5.0, original_amount=5.0, currency="EUR", category_id=old.id,
                            running_balance=0.0)
    db_session.add_all([*rows, untouched])
    db_session.commit()

    response = client.patch("/transactions/bulk", json={
        "ids": [tx.id for tx in rows], "category_id": new.id, "merchant": "New Merchant", "is_recurring": True,
    })

    assert response.status_code == 204
    with fresh_db() as s:
        for tx in rows:
            stored = s.get(Transaction, tx.id)
            assert (stored.category_id, stored.merchant, stored.is_recurring) == (new.id, "New Merchant", True)
        other = s.get(Transaction, untouched.id)
        assert (other.category_id, other.merchant, other.is_recurring) == (old.id, "M3", False)
