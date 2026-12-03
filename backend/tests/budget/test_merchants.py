"""Routes des marchands : création, normalisation automatique, suggestions. Effet relu dans une session neuve.

Les cas sans HTTP (alias en double, marchand introuvable, règles de catégorisation) sont dans
`test_merchants_service.py`."""
from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.domain.finance import month_label_from_date
from app.models.account import Account
from app.models.merchant import Merchant
from app.models.transaction import Transaction

DATE = datetime(2026, 6, 10)


@pytest.fixture
def account(db_session: Session) -> Account:
    acc = Account(name="Bank", type="courant", currency="EUR", active=True)
    db_session.add(acc)
    db_session.commit()
    return acc


def _tx(db_session: Session, account: Account, merchant: str, amount: float = 10.0) -> Transaction:
    """Règle 1 : montant positif, le sens est porté par `type`."""
    tx = Transaction(account_id=account.id, date=DATE, month_label=month_label_from_date(DATE), type="Sortie",
                     merchant=merchant, amount=amount, original_amount=amount, currency="EUR", running_balance=0.0)
    db_session.add(tx)
    db_session.commit()
    return tx


def test_create_merchant_stores_aliases_and_links_existing_transactions(client: TestClient, db_session, fresh_db,
                                                                         account):
    first, second = _tx(db_session, account, "CB CARREFOUR 12"), _tx(db_session, account, "CB CARREFOUR 12")

    response = client.post("/merchants/", json={"name": "Carrefour", "aliases": ["CB CARREFOUR 12", "CARREFOUR MKT"]})

    assert response.status_code == 201
    assert response.json()["name"] == "Carrefour"
    with fresh_db() as s:
        merchant = s.get(Merchant, response.json()["id"])
        assert sorted(a.label for a in merchant.aliases) == ["CARREFOUR MKT", "CB CARREFOUR 12"]
        for tx_id in (first.id, second.id):
            tx = s.get(Transaction, tx_id)
            assert tx.merchant_id == merchant.id
            assert tx.merchant == "CB CARREFOUR 12"  # règle 7 : libellé bancaire intact


def test_auto_normalize_links_only_matching_transactions(client: TestClient, db_session, fresh_db, account):
    merchant_id = client.post("/merchants/", json={"name": "Amazon", "aliases": ["AMZN Digital"]}).json()["id"]
    matching = _tx(db_session, account, "AMZN Digital")
    other = _tx(db_session, account, "Other Shop", amount=20.0)

    response = client.post("/merchants/auto-normalize")

    assert response.status_code == 200
    assert response.json()["normalized_count"] == 1
    with fresh_db() as s:
        assert s.get(Transaction, matching.id).merchant_id == merchant_id
        assert s.get(Transaction, other.id).merchant_id is None


def test_suggestions_list_frequent_unnormalized_labels(client: TestClient, db_session, account):
    for _ in range(6):
        _tx(db_session, account, "POPULAR SHOP")
    _tx(db_session, account, "RARE SHOP")

    response = client.get("/merchants/suggestions/unnormalized?min_count=5")

    assert response.status_code == 200
    assert [(s["label"], s["count"]) for s in response.json()] == [("POPULAR SHOP", 6)]
