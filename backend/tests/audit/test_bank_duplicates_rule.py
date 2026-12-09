"""Centre d'Actions : opération bancaire importée dans le doute, doublon possible d'une saisie."""
import asyncio
from datetime import datetime

from app.models.transaction import Transaction
from app.services import audit
from app.services.budget import bank_merge
from tests.comptes.banking_fakes import make_account


def _tx(db, account_id, merchant, day, external_ref=None, **extra):
    tx = Transaction(account_id=account_id, date=datetime(2026, 11, day), month_label="2026-11", type="Sortie",
                     merchant=merchant, amount=2.5, currency="EUR", original_amount=2.5, running_balance=0.0,
                     external_ref=external_ref, **extra)
    db.add(tx)
    db.commit()
    return tx


def _actions(db):
    return [a for a in asyncio.run(audit.compute_action_center(db)).actions if a.id.startswith("bank-duplicate-")]


def test_possible_duplicate_shows_both_lines_until_resolved(db_session):
    account = make_account(db_session)
    manual = _tx(db_session, account.id, "Café", 11)
    bank = _tx(db_session, account.id, "CB BAR DU COIN", 12, external_ref="r1", possible_duplicate_of_id=manual.id)

    [action] = _actions(db_session)

    assert (action.id, action.type, action.severity, action.action_type) == (
        f"bank-duplicate-{bank.id}", "audit", "medium", "modal_bank_duplicate")
    for fragment in ("CB BAR DU COIN", "Café", "2,50", "12/11/2026"):
        assert fragment in action.description
    assert action.metadata == {"bank_id": bank.id, "manual_id": manual.id}
    assert [s["id"] for s in action.samples] == [bank.id, manual.id]

    bank_merge.keep_both(db_session, bank.id)
    assert _actions(db_session) == []
