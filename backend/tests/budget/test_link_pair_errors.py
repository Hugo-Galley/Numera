"""`link_pair` refuse une paire invalide par une erreur métier (422 traduite), jamais une `ValueError` (500)."""
from datetime import datetime

import pytest

from app.core.errors import BusinessRuleError
from app.models.account import Account
from app.models.transaction import Transaction
from app.services.budget.transfers import link_pair


@pytest.fixture
def sortie(db_session) -> Transaction:
    account = Account(name="Courant", type="courant", currency="EUR")
    db_session.add(account)
    db_session.flush()
    tx = Transaction(account_id=account.id, date=datetime(2026, 1, 5), month_label="2026-01", type="Sortie",
                     merchant="Virement", amount=10.0, currency="EUR", original_amount=10.0, running_balance=0.0)
    db_session.add(tx)
    db_session.flush()
    return tx


def test_unknown_kind_is_a_business_error(db_session, sortie):
    with pytest.raises(BusinessRuleError):
        link_pair(db_session, sortie, sortie, "autre", "manual")


def test_link_to_itself_is_a_business_error(db_session, sortie):
    with pytest.raises(BusinessRuleError):
        link_pair(db_session, sortie, sortie, "regular", "manual")
