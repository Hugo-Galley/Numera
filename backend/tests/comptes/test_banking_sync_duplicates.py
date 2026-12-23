"""Synchro bancaire : achats identiques, opérations supprimées, relevé CSV rejoué, découvert de départ, devises."""
from datetime import timedelta

import pytest

from app.models.transaction import Transaction
from app.services.budget import bank_merge
from app.services.comptes.banking import links as link_service
from app.services.comptes.banking import sync as sync_service
from tests.clock import FROZEN_NOW
from tests.comptes.banking_fakes import connected_session, make_account, sync, tx_row

pytestmark = pytest.mark.usefixtures("frozen_clock")
TODAY = FROZEN_NOW.date()
YESTERDAY = TODAY - timedelta(days=1)


@pytest.fixture
def bank(client, db_session, fake_bank, frozen_clock):
    """Compte à 1000 € relié et déjà synchronisé une fois ; `run(*lignes)` = la banque renvoie ces lignes."""
    account = make_account(db_session)
    created = client.post("/transactions", json={
        "account_id": account.id, "date": "2026-11-01T00:00:00", "type": "Solde Initial", "amount": 1000,
        "merchant": "Solde Initial"})
    assert created.status_code in (200, 201), created.text

    @sync
    async def link():
        read = await connected_session(db_session, fake_bank)
        link_service.link_account(db_session, account.id, read.id, "uid-1")

    @sync
    async def run(*rows, balance=1000.0):
        fake_bank.transactions["uid-1"] = list(rows)
        fake_bank.set_balance("uid-1", balance)
        result = await sync_service.sync_link(db_session, account.id)
        db_session.expire_all()
        frozen_clock.tick(timedelta(hours=9))
        return result

    link()
    run()
    return account.id, run


def _enter(client, account_id, amount, merchant, day=YESTERDAY, **extra):
    response = client.post("/transactions", json={
        "account_id": account_id, "date": f"{day.isoformat()}T00:00:00", "type": "Sortie", "amount": amount,
        "merchant": merchant, **extra})
    assert response.status_code in (200, 201), response.text
    return response.json()["id"]


def _expenses(db, account_id):
    db.expire_all()
    return db.query(Transaction).filter_by(account_id=account_id, type="Sortie").order_by(Transaction.id).all()


def _balance(client, account_id):
    return client.get(f"/accounts/{account_id}").json()["balance"]


def _import(client, account_id, csv):
    response = client.post("/import/commit", data={"account_id": str(account_id)},
                           files={"file": ("releve.csv", csv.encode(), "text/csv")})
    assert response.status_code == 200, response.text
    return response.json()


# --- Achats identiques ---

@pytest.mark.parametrize("newest_first", [False, True])
def test_identical_purchase_received_later_is_kept(client, db_session, bank, newest_first):
    account_id, run = bank
    first, second = (tx_row(ref, YESTERDAY, 3, name="CAFE") for ref in ("r1", "r2"))
    run(first, balance=997)
    result = run(*((second, first) if newest_first else (first, second)), balance=994)
    assert (result.last_imported, result.balance_gap) == (1, None)
    assert _balance(client, account_id) == 994
    assert run(first, second, balance=994).last_imported == 0


def test_same_operation_with_a_new_reference_is_not_duplicated(client, db_session, bank):
    """Certaines banques changent la référence d'une opération : sans l'ancienne référence, même clé = même opération."""
    account_id, run = bank
    run(tx_row("r1", YESTERDAY, 3, name="CAFE"), balance=997)
    assert run(tx_row("r1-bis", YESTERDAY, 3, name="CAFE"), balance=997).last_imported == 0
    assert _balance(client, account_id) == 997


@pytest.mark.parametrize("labels", [("CAFE", "CAFE"), ("SARL CAFE", "CAFE")])
def test_two_identical_purchases_with_one_typed_by_hand_are_both_kept(client, db_session, bank, labels):
    account_id, run = bank
    _enter(client, account_id, 3, "CAFE")
    rows = [tx_row(f"r{i}", YESTERDAY, 3, name=label) for i, label in enumerate(labels, 1)]
    result = run(*rows, balance=994)
    assert (result.last_merged, result.last_imported, result.balance_gap) == (1, 1, None)
    assert _balance(client, account_id) == 994
    assert run(*rows, balance=994).last_imported == 0


# --- Opérations supprimées ---

@pytest.mark.parametrize("bulk", [False, True])
def test_deleted_bank_operation_does_not_come_back(client, db_session, bank, bulk):
    account_id, run = bank
    row = tx_row("r1", YESTERDAY, 20, name="ERREUR")
    run(row, balance=980)
    [tx] = _expenses(db_session, account_id)
    response = (client.post("/transactions/bulk-delete", json={"ids": [tx.id]}) if bulk
                else client.delete(f"/transactions/{tx.id}"))
    assert response.status_code in (200, 204)
    assert run(row, balance=980).last_imported == 0
    assert _expenses(db_session, account_id) == []
    # un autre achat identique, lui, entre bien
    assert run(row, tx_row("r2", YESTERDAY, 20, name="ERREUR"), balance=980).last_imported == 1


def test_deleted_merged_entry_does_not_come_back(client, db_session, bank):
    account_id, run = bank
    manual = _enter(client, account_id, 20, "Pain")
    row = tx_row("r1", YESTERDAY, 20, name="PAIN")
    assert run(row, balance=980).last_merged == 1
    assert client.delete(f"/transactions/{manual}").status_code == 204
    result = run(row, balance=980)
    assert (result.last_imported, result.last_merged) == (0, 0)
    assert _expenses(db_session, account_id) == []


# --- Relevé CSV rejoué ---

CSV = "Date;Commercant;Montant;Type\n15/11/2026;CB CARREFOUR CITY 15/11;42,50;Sortie\n"


def test_csv_replayed_after_a_bank_merge_adds_nothing(client, db_session, bank):
    account_id, run = bank
    assert _import(client, account_id, CSV)["imported"] == 1
    row = tx_row("r1", YESTERDAY, 42.5, name="Carrefour")
    assert run(row, balance=957.5).last_merged == 1
    assert _import(client, account_id, CSV)["imported"] == 0
    assert run(row, balance=957.5).last_imported == 0
    assert _balance(client, account_id) == 957.5


def test_csv_replayed_after_merge_then_separation_adds_nothing(client, db_session, bank):
    account_id, run = bank
    _import(client, account_id, CSV)
    row = tx_row("r1", YESTERDAY, 42.5, name="Carrefour")
    run(row, balance=957.5)
    [tx] = _expenses(db_session, account_id)
    bank_merge.unmerge(db_session, tx.id)
    assert _import(client, account_id, CSV)["imported"] == 0
    assert run(row, balance=957.5).last_imported == 0
    assert len(_expenses(db_session, account_id)) == 2


# --- Découvert de départ ---

@sync
async def test_initial_overdraft_is_neither_an_expense_nor_an_income(client, db_session, fake_bank):
    account = make_account(db_session)
    read = await connected_session(db_session, fake_bank)
    link_service.link_account(db_session, account.id, read.id, "uid-1")
    fake_bank.set_balance("uid-1", -300)
    link = await sync_service.sync_link(db_session, account.id)
    assert link.balance_gap is None
    db_session.expire_all()
    rows = db_session.query(Transaction).filter_by(account_id=account.id).all()
    assert all(t.amount >= 0 for t in rows)
    assert _balance(client, account.id) == -300
    opening = min(t.date for t in rows)
    for scope in ({}, {"account_id": account.id}):
        budget = client.get("/analytics/budget", params={"month": opening.month, "year": opening.year, **scope}).json()
        assert (budget["depenses_totales"], budget["depenses_reelles"], budget["revenus_totaux"]) == (0, 0, 0)
    # Relier un compte à découvert n'est pas une perte : le découvert de départ est retranché, comme un Solde Initial
    report = client.get("/analytics/monthly-report", params={"month": opening.month, "year": opening.year}).json()
    wrapped = client.get("/analytics/wrapped", params={"year": opening.year}).json()["totals"]
    assert (report["net_worth_change"], wrapped["net_worth_change"]) == (0, 0)


# --- Saisie en devise ---

def test_foreign_entry_followed_by_a_slightly_different_debit_is_flagged(client, db_session, bank):
    """108 $ saisis (100 €), débités 100,40 € : doublon possible ; confirmé, le montant débité l'emporte."""
    account_id, run = bank
    manual = _enter(client, account_id, 108, "AMAZON US", currency="USD")
    result = run(tx_row("r1", YESTERDAY, 100.4, name="AMAZON US"), balance=899.6)
    assert (result.last_imported, result.last_merged) == (1, 0)
    flagged = next(t for t in _expenses(db_session, account_id) if t.external_ref == "r1")
    assert flagged.possible_duplicate_of_id == manual

    assert client.post(f"/transactions/{flagged.id}/merge-duplicate").status_code == 200
    [kept] = _expenses(db_session, account_id)
    assert (kept.id, kept.amount, kept.original_amount, kept.currency) == (manual, 100.4, 108, "USD")
    assert _balance(client, account_id) == 899.6

    assert client.post(f"/transactions/{manual}/unmerge").status_code == 200
    entry, debit = _expenses(db_session, account_id)
    assert (entry.amount, entry.original_amount, entry.currency) == (100, 108, "USD")
    assert (debit.amount, debit.original_amount, debit.currency, debit.external_ref) == (100.4, 100.4, "EUR", "r1")


def test_debit_far_from_the_foreign_entry_or_entry_in_account_currency_is_not_flagged(client, db_session, bank):
    account_id, run = bank
    _enter(client, account_id, 108, "AMAZON US", currency="USD")
    _enter(client, account_id, 50, "Librairie")
    run(tx_row("r1", YESTERDAY, 120, name="AMAZON US"), tx_row("r2", YESTERDAY, 50.4, name="Librairie"))
    assert [t.possible_duplicate_of_id for t in _expenses(db_session, account_id) if t.external_ref] == [None, None]


def test_network_is_never_awaited_while_a_write_is_pending(db_session, fresh_db, bank, monkeypatch):
    """Deux opérations en devises : le taux de la première est écrit avant que le second soit demandé au réseau."""
    from sqlalchemy import text

    from app.services.comptes import exchange_rates
    account_id, run = bank

    async def rate(day, currency):
        with fresh_db() as other:
            other.execute(text("PRAGMA busy_timeout = 100"))
            other.execute(text("UPDATE accounts SET name = name"))
            other.commit()
        return {"USD": 1.25, "GBP": 0.8}[currency]

    monkeypatch.setattr(exchange_rates, "fetch_historical_rate", rate)
    result = run(tx_row("r1", YESTERDAY, 50, currency="USD"), tx_row("r2", YESTERDAY, 8, currency="GBP"), balance=950)
    assert result.last_error is None
    assert [t.amount for t in _expenses(db_session, account_id)] == [40.0, 10.0]
