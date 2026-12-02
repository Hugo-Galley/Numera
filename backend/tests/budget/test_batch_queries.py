"""Lectures par lot : pas de requête par ligne dans le crédit des virements différés ni dans `sync_offsets`."""
import asyncio
from datetime import datetime, timedelta

from app.models.account import Account
from app.models.recurring_transaction import RecurringTransaction
from app.models.transaction import Transaction
from app.services.budget import recurring, reimbursements

N = 1000


def _tx(account_id: int, **kwargs) -> Transaction:
    defaults = {"account_id": account_id, "date": datetime(2026, 1, 5), "month_label": "2026-01", "type": "Sortie",
                    "merchant": "Virement", "amount": 10.0, "currency": "EUR", "original_amount": 10.0, "running_balance": 0.0}
    return Transaction(**{**defaults, **kwargs})


def test_credit_pending_transfers_loads_rules_and_accounts_once(db_session, measure_queries):
    source = Account(name="Courant", type="courant", currency="EUR")
    dest = Account(name="Livret", type="epargne", currency="EUR")
    db_session.add_all([source, dest])
    db_session.flush()
    rules = [RecurringTransaction(name=f"R{i}", amount=10.0, type="Sortie", frequency="monthly", account_id=source.id,
                                  transfer_to_account_id=dest.id, start_date=datetime(2025, 1, 1))
             for i in range(N)]
    db_session.add_all(rules)
    db_session.flush()
    # Sorties déjà liées : l'échéance est seulement levée (le cas où chaque sortie coûtait trois lectures)
    db_session.add_all([_tx(source.id, recurring_transaction_id=rule.id, is_transfer=True,
                            transfer_credit_due=datetime(2026, 1, 6)) for rule in rules])
    db_session.commit()
    db_session.expunge_all()

    credited, queries = measure_queries(lambda: asyncio.run(
        recurring._credit_pending_transfers(db_session, datetime(2026, 1, 10))))

    assert credited == 0
    assert queries < 20
    assert db_session.query(Transaction).filter(Transaction.transfer_credit_due.isnot(None)).count() == 0


def test_sync_offsets_reads_totals_in_batch(db_session, measure_queries):
    account = Account(name="Courant", type="courant", currency="EUR")
    db_session.add(account)
    db_session.flush()
    txs = [_tx(account.id, date=datetime(2026, 1, 1) + timedelta(hours=i), reimbursement_offset=99.0) for i in range(N)]
    db_session.add_all(txs)
    db_session.commit()
    ids = {tx.id for tx in txs}
    db_session.expunge_all()

    _, queries = measure_queries(lambda: reimbursements.sync_offsets(db_session, ids))

    assert queries < 20
    db_session.flush()
    assert {tx.reimbursement_offset for tx in db_session.query(Transaction)} == {0.0}
