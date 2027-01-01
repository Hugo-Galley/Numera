"""Journal des modifications d'un agent : lecture, annulation, purge."""
from datetime import timedelta

import pytest

from app.core.time import utcnow_naive
from app.models.agent_edit import AgentEdit, AgentEditChange
from app.models.category import Category
from app.models.merchant import Merchant
from app.models.reimbursement import ReimbursementClaim
from app.models.transaction import Transaction
from app.models.transaction_split import TransactionSplit
from app.models.transfer_rule import TransferRule
from tests.systeme.agent_edits_support import account, as_owner, make_token, transaction, undo

pytestmark = pytest.mark.usefixtures("frozen_clock")


@pytest.fixture
def agent(client):
    return make_token(client)


def _edit(client, agent, tx_id, **body) -> int:
    response = client.patch(f"/agent-edits/transactions/{tx_id}", headers=agent, json=body)
    assert response.status_code == 200, response.text
    return response.json()["id"]


def test_undo_restores_values_and_balances(client, db_session, fresh_db, agent):
    courant = account(db_session)
    tx, later = transaction(db_session, courant, 10.0, day=3), transaction(db_session, courant, 5.0, day=8)
    edit = _edit(client, agent, tx.id, amount=30.0, type="Entree", date="2026-11-04T00:00:00", note="x")
    result = undo(client, edit)
    assert (result["restored"], result["skipped"]) == (1, [])
    with fresh_db() as s:
        row = s.get(Transaction, tx.id)
        assert (row.amount, row.original_amount, row.type, row.note, row.date.day) == (10.0, 10.0, "Sortie", None, 3)
        assert s.get(Transaction, later.id).running_balance == -15.0
        assert s.get(AgentEdit, edit).undone_at is not None
    assert client.post("/admin/agent-edits/undo", json={"ids": [edit]}).status_code == 409
    assert client.post("/admin/agent-edits/undo", json={"ids": [999]}).status_code == 404


def test_undo_leaves_rows_changed_since(client, db_session, fresh_db, agent):
    courant = account(db_session)
    kept, restored = transaction(db_session, courant, 10.0, day=3), transaction(db_session, courant, 10.0, day=4)
    category = Category(name="Courses", type="depense")
    mine = Category(name="Resto", type="depense")
    db_session.add_all([category, mine])
    db_session.commit()
    body = {"ids": [kept.id, restored.id], "category_id": category.id}
    edit = client.patch("/agent-edits/transactions", headers=agent, json=body).json()["id"]
    as_owner()
    client.patch(f"/transactions/{kept.id}", json={"category_id": mine.id})
    result = undo(client, edit)
    assert result["restored"] == 1
    assert len(result["skipped"]) == 1
    assert result["skipped"][0]["label"] == "CARREFOUR CITY"
    with fresh_db() as s:
        assert s.get(Transaction, kept.id).category_id == mine.id
        assert s.get(Transaction, restored.id).category_id is None


def test_nothing_restored_leaves_the_edit_open(client, db_session, fresh_db, agent):
    tx = transaction(db_session, account(db_session), 10.0)
    old = _edit(client, agent, tx.id, note="un")
    recent = _edit(client, agent, tx.id, note="deux")
    assert undo(client, old)["restored"] == 0
    with fresh_db() as s:
        assert s.get(AgentEdit, old).undone_at is None
    # Les deux ensemble : de la plus récente à la plus ancienne
    assert undo(client, old, recent)["restored"] == 2
    with fresh_db() as s:
        assert s.get(Transaction, tx.id).note is None


def test_undo_unlinks_both_sides_of_an_automatic_transfer(client, db_session, fresh_db, agent):
    courant, livret = account(db_session), account(db_session, "Livret", "epargne")
    db_session.add(TransferRule(source_account_id=courant.id, dest_account_id=livret.id, is_active=True))
    sortie, entree = transaction(db_session, courant, 90.0), transaction(db_session, livret, 100.0, type_="Entree")
    edit = _edit(client, agent, sortie.id, amount=100.0)
    assert undo(client, edit)["restored"] == 2
    with fresh_db() as s:
        rows = [s.get(Transaction, i) for i in (sortie.id, entree.id)]
        assert [(r.is_transfer, r.linked_transaction_id) for r in rows] == [(False, None), (False, None)]
        assert rows[0].amount == 90.0


def test_transfer_sides_are_left_together(client, db_session, fresh_db, agent):
    courant, livret = account(db_session), account(db_session, "Livret", "epargne")
    db_session.add(TransferRule(source_account_id=courant.id, dest_account_id=livret.id, is_active=True))
    sortie, entree = transaction(db_session, courant, 90.0), transaction(db_session, livret, 100.0, type_="Entree")
    edit = _edit(client, agent, sortie.id, amount=100.0)
    as_owner()
    assert client.patch(f"/transactions/{sortie.id}", json={"amount": 100.5}).status_code == 200
    assert undo(client, edit)["restored"] == 0
    with fresh_db() as s:
        assert s.get(Transaction, entree.id).linked_transaction_id == sortie.id


def test_undo_restores_a_split(client, db_session, fresh_db, agent):
    a, b, c = (Category(name=n, type="depense") for n in "ABC")
    db_session.add_all([a, b, c])
    db_session.commit()
    tx = transaction(db_session, account(db_session), 10.0, category_id=a.id)
    tx.splits = [TransactionSplit(category_id=a.id, amount=6.0, note="n"), TransactionSplit(category_id=b.id, amount=4.0)]
    db_session.commit()
    undo(client, _edit(client, agent, tx.id, category_id=c.id))
    with fresh_db() as s:
        row = s.get(Transaction, tx.id)
        assert row.category_id == a.id
        assert [(p.category_id, p.amount, p.note) for p in row.splits] == [(a.id, 6.0, "n"), (b.id, 4.0, None)]


def test_created_category_is_removed_only_when_unused(client, db_session, fresh_db, agent):
    tx = transaction(db_session, account(db_session), 10.0)
    created = client.post("/agent-edits/categories", headers=agent, json={"name": "Animaux", "type": "depense"}).json()
    category_id = created["changes"][0]["row_id"]
    used = _edit(client, agent, tx.id, category_id=category_id)
    assert undo(client, created["id"])["restored"] == 0
    with fresh_db() as s:
        assert s.get(Transaction, tx.id).category_id == category_id
    assert undo(client, created["id"], used)["restored"] == 2
    with fresh_db() as s:
        assert s.query(Category).count() == 0


def test_an_old_journal_about_merchant_labels_stays_readable_and_is_refused_cleanly(client, db_session, fresh_db, agent):
    """Avant les règles à plusieurs textes, un agent créait des marchands avec leurs libellés (`merchant_aliases`)."""
    merchant = Merchant(name="Carrefour")
    db_session.add(merchant)
    db_session.flush()
    edit = AgentEdit(token_id=1, token_name="Claude", action="merchant_created", subject="Carrefour", touched_transactions=0)
    edit.changes = [AgentEditChange(entity="merchants", row_id=merchant.id, label="Carrefour", after={"name": "Carrefour"}),
                    AgentEditChange(entity="merchant_aliases", row_id=4, label="CB CARREFOUR",
                                    after={"merchant_id": merchant.id, "label": "CB CARREFOUR"})]
    db_session.add(edit)
    db_session.commit()
    as_owner()
    listed = client.get(f"/admin/agent-edits/{edit.id}")
    assert listed.status_code == 200, listed.text
    result = undo(client, edit.id)
    assert (result["restored"], {r["label"] for r in result["skipped"]}) == (0, {"Carrefour", "CB CARREFOUR"})
    with fresh_db() as s:
        assert s.query(Merchant).count() == 1


def test_undo_respects_a_reimbursement_added_since(client, db_session, fresh_db, agent):
    tx = transaction(db_session, account(db_session), 10.0)
    edit = _edit(client, agent, tx.id, amount=50.0)
    db_session.add(ReimbursementClaim(transaction_id=tx.id, debtor="Paul", expected_amount=40.0))
    db_session.commit()
    result = undo(client, edit)
    assert result["restored"] == 0
    assert result["skipped"][0]["reason"]
    with fresh_db() as s:
        assert s.get(Transaction, tx.id).amount == 50.0


def test_undo_respects_an_initial_balance_added_since(client, db_session, fresh_db, agent):
    courant = account(db_session)
    tx = transaction(db_session, courant, 10.0, day=3)
    edit = _edit(client, agent, tx.id, date="2026-11-10T00:00:00")
    transaction(db_session, courant, 100.0, day=6, type_="Solde Initial")
    assert undo(client, edit)["restored"] == 0
    with fresh_db() as s:
        assert s.get(Transaction, tx.id).date.day == 10


def test_history_lists_newest_first_with_readable_details(client, db_session, agent):
    tx = transaction(db_session, account(db_session), 10.0)
    category = Category(name="Courses", type="depense")
    db_session.add(category)
    db_session.commit()
    first = _edit(client, agent, tx.id, note="a")
    second = _edit(client, agent, tx.id, category_id=category.id)
    as_owner()
    page = client.get("/admin/agent-edits?limit=1").json()
    assert page["total"] == 2
    assert [e["id"] for e in page["items"]] == [second]
    assert "CARREFOUR CITY" in page["items"][0]["summary"]
    assert "CARREFOUR CITY" in client.get("/admin/agent-edits", headers={"Accept-Language": "en"}).json()["items"][1]["summary"]
    detail = client.get(f"/admin/agent-edits/{second}").json()
    assert detail["changes"][0]["fields"] == [{"field": "category_id", "before": None, "after": "Courses"}]
    assert client.get("/admin/agent-edits/999").status_code == 404
    assert first < second


def test_old_entries_are_purged(client, db_session, fresh_db, agent):
    from app.services.systeme.agent_edits.history import purge_old_edits

    tx = transaction(db_session, account(db_session), 10.0)
    old, recent = _edit(client, agent, tx.id, note="a"), _edit(client, agent, tx.id, note="b")
    db_session.get(AgentEdit, old).created_at = utcnow_naive() - timedelta(days=366)
    db_session.commit()
    purge_old_edits(db_session)
    with fresh_db() as s:
        assert [e.id for e in s.query(AgentEdit)] == [recent]
        assert {c.edit_id for c in s.query(AgentEditChange)} == {recent}
