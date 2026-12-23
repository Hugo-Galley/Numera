"""« Dernière activité » (bandeau du tableau de bord) et « vérifié » (revue de mois) sont deux dates distinctes (règle 8)."""
import re
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from app.models.account import Account
from app.services.comptes.banking import sync as sync_service
from tests.clock import FROZEN_NOW
from tests.comptes.banking_fakes import make_account, sync, tx_row
from tests.comptes.test_banking_sync_service import _linked

pytestmark = pytest.mark.usefixtures("frozen_clock")
OLD = datetime(2026, 9, 1)
DAY = "2026-10-20T00:00:00"  # FROZEN_NOW : 16 novembre 2026


@pytest.fixture
def make(db_session):
    def _make(type_="courant"):
        account = Account(name=type_, type=type_, currency="EUR", active=True, last_verified_at=OLD, last_activity_at=OLD)
        db_session.add(account)
        db_session.commit()
        return account.id
    return _make


@pytest.fixture
def dates(fresh_db):
    def _dates(account_id):
        with fresh_db() as s:
            account = s.get(Account, account_id)
            return account.last_verified_at, account.last_activity_at
    return _dates


def _ok(response):
    assert response.status_code in (200, 201), response.text
    return response.json()


def _expense(client, account_id, date=DAY):
    return _ok(client.post("/transactions", json={
        "account_id": account_id, "date": date, "type": "Sortie", "amount": 10, "merchant": "OUBLI"}))


def test_entering_a_transaction_is_activity_not_verification(client, make, dates):
    account_id = make()
    _expense(client, account_id)
    assert dates(account_id) == (OLD, FROZEN_NOW)


def test_entering_an_investment_operation_is_activity_not_verification(client, make, dates):
    account_id = make("investissement")
    _ok(client.post("/investment-transactions", json={"account_id": account_id, "date": DAY, "type": "versement", "amount": 100}))
    assert dates(account_id) == (OLD, FROZEN_NOW)


def test_entering_a_snapshot_is_activity_not_verification(client, make, dates):
    account_id = make("assurance_vie")
    _ok(client.post("/balance-snapshots", json={"account_id": account_id, "date": DAY, "current_value": 100}))
    assert dates(account_id) == (OLD, FROZEN_NOW)


def test_importing_a_statement_is_activity_unless_it_adds_nothing(client, make, dates, frozen_clock):
    account_id = make()
    csv = "Date,Commercant,Montant,Type\n20/10/2026,CAFE,3.50,Sortie\n"

    def upload():
        _ok(client.post("/import/commit", data={"account_id": str(account_id)}, files={"file": ("a.csv", csv.encode(), "text/csv")}))

    upload()
    assert dates(account_id) == (OLD, FROZEN_NOW)
    frozen_clock.tick(timedelta(days=1))
    upload()  # tout est doublon
    assert dates(account_id) == (OLD, FROZEN_NOW)


def test_explicit_verification_sets_both_dates(client, make, dates):
    account_id = make()
    _ok(client.post(f"/accounts/{account_id}/verify"))
    assert dates(account_id) == (FROZEN_NOW, FROZEN_NOW)


@pytest.mark.parametrize(("bank_balance", "expected"), [(0, FROZEN_NOW), (5, OLD)])
def test_reconciliation_verifies_only_when_balances_match(client, make, dates, bank_balance, expected):
    account_id = make()
    _ok(client.post(f"/accounts/{account_id}/reconcile", json={"date": "2026-11-16", "bank_balance": bank_balance}))
    assert dates(account_id) == (expected, expected)


def test_forgotten_expense_keeps_the_account_to_reconcile(client, make):
    """Avant : la saisie marquait le compte vérifié, la revue le proposait en « rien n'a bougé »."""
    account_id = make()
    _expense(client, account_id)
    accounts = _ok(client.get("/month-review", params={"year": 2026, "month": 10}))["accounts"]["accounts"]
    assert [(a["group"], a["verified_since_month_end"]) for a in accounts] == [("reconcile", False)]


def test_accounts_expose_both_dates(client, make):
    make()
    account = _ok(client.get("/accounts"))[0]
    assert (account["last_verified_at"], account["last_activity_at"]) == (OLD.isoformat(), OLD.isoformat())


@sync
async def test_bank_sync_with_a_gap_is_activity_not_verification(db_session, fake_bank, dates):
    account = make_account(db_session)
    account.last_verified_at = account.last_activity_at = OLD
    await _linked(db_session, fake_bank, account)
    await sync_service.sync_link(db_session, account.id)  # compte vide : solde de départ calé sur la banque, donc vérifié
    db_session.get(Account, account.id).last_verified_at = OLD
    db_session.commit()
    fake_bank.transactions["uid-1"] = [tx_row("r1", FROZEN_NOW.date(), 10)]
    fake_bank.set_balance("uid-1", 12345)

    link = await sync_service.sync_link(db_session, account.id)

    assert link.last_imported == 1
    assert link.balance_gap
    assert dates(account.id) == (OLD, FROZEN_NOW)


def test_only_the_activity_module_writes_the_dates():
    app = Path(__file__).parents[2] / "app"
    writers = {p.relative_to(app).as_posix() for p in app.rglob("*.py")
               if re.search(r"\.last_(verified|activity)_at\s*=[^=]", p.read_text(encoding="utf-8"))}
    assert writers == {"services/comptes/activity.py"}
