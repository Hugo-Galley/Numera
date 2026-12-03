"""N+1 de l'audit et de la trésorerie : un nombre de requêtes constant quel que soit le volume."""
import asyncio
from datetime import datetime, timedelta

from freezegun import freeze_time

from app.models.account import Account
from app.models.balance_snapshot import BalanceSnapshot
from app.models.recurring_transaction import RecurringTransaction
from app.models.transaction import Transaction
from app.services.analytics.reports.cashflow import compute_cashflow_projection
from app.services.audit import data_audit
from app.services.audit.context import AuditContext
from app.services.audit.rules import rule_suggestions

NOW = datetime(2026, 6, 15, 12, 0)


def _tx(account_id: int, merchant: str, day: datetime, kind: str = "Sortie") -> Transaction:
    return Transaction(account_id=account_id, date=day, month_label=day.strftime("%Y-%m"), type=kind,
                       merchant=merchant, amount=10.0, currency="EUR", original_amount=10.0, running_balance=0.0)


def _account(db, type_: str = "courant", name: str = "Courant") -> Account:
    account = Account(name=name, type=type_, currency="EUR", active=True)
    db.add(account)
    db.flush()
    return account


def test_rule_suggestions_reads_rules_once(db_session, measure_queries):
    account = _account(db_session)
    db_session.add_all([_tx(account.id, f"Marchand {m}", NOW - timedelta(days=d))
                        for m in range(200) for d in range(1, 6)])  # 1 000 transactions, 200 marchands
    db_session.commit()

    actions, queries = measure_queries(lambda: rule_suggestions.detect(AuditContext(db=db_session, now=NOW)))

    assert len(actions) == 200
    assert queries < 10


@freeze_time(NOW)
def test_cashflow_projection_reads_last_occurrences_in_batch(db_session, measure_queries):
    account = _account(db_session)
    rules = [RecurringTransaction(name=f"R{i}", amount=10.0, type="Sortie", frequency="monthly",
                                  account_id=account.id, start_date=datetime(2026, 1, 1), is_active=True)
             for i in range(200)]
    db_session.add_all(rules)
    db_session.flush()
    db_session.add_all([_tx(account.id, f"R{i}", NOW - timedelta(days=d)) for i in range(200) for d in (5, 35)])
    for tx, rule in zip(db_session.new, [r for r in rules for _ in (5, 35)], strict=False):
        tx.recurring_transaction_id = rule.id
    db_session.commit()

    _, queries = measure_queries(lambda: asyncio.run(compute_cashflow_projection(db_session, days=30)))

    assert queries < 60


@freeze_time(NOW)
def test_data_audit_reads_accounts_in_batch(db_session, measure_queries):
    for i in range(200):
        account = _account(db_session, "investissement", f"CTO {i:03d}")
        db_session.add(BalanceSnapshot(account_id=account.id, date=NOW - timedelta(days=60), current_value=100.0))
        db_session.add_all([_tx(account.id, "Versement", NOW - timedelta(days=d), "Entree") for d in range(1, 6)])
    db_session.commit()

    result, queries = measure_queries(lambda: data_audit.compute_data_audit(db_session))

    assert queries < 60
    ids = {issue.id for issue in result.issues}
    assert {"stale-investment-snapshots", "missing-initial-balances"} <= ids
