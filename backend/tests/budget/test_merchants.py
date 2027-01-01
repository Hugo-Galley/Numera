"""Noms affichés des marchands : lecture seule, ils se donnent dans les règles de classement."""
from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.domain.finance import month_label_from_date
from app.models.account import Account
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


def test_suggestions_list_frequent_unnormalized_labels(client: TestClient, db_session, account):
    for _ in range(6):
        _tx(db_session, account, "POPULAR SHOP")
    _tx(db_session, account, "RARE SHOP")

    response = client.get("/merchants/suggestions/unnormalized?min_count=5")

    assert response.status_code == 200
    assert [(s["label"], s["count"]) for s in response.json()] == [("POPULAR SHOP", 6)]


@pytest.mark.parametrize(("method", "path"), [("post", "/merchants"), ("put", "/merchants/1"), ("delete", "/merchants/1"),
                                              ("post", "/merchants/1/aliases"), ("post", "/merchants/auto-normalize")])
def test_merchants_can_no_longer_be_written(client: TestClient, method, path):
    assert client.request(method, path, json={"name": "x", "label": "x"}).status_code in (404, 405)
