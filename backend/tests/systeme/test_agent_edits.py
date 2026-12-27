"""Modifications faites par un agent : effet en base, journal complet, limites."""
import pytest

from app.models.agent_edit import AgentEdit, AgentEditChange
from app.models.categorization_rule import CategorizationRule
from app.models.category import Category
from app.models.category_group import CategoryGroup
from app.models.investment_transaction import InvestmentTransaction
from app.models.merchant import Merchant, MerchantAlias
from app.models.tag import Tag
from app.models.transaction import Transaction
from app.models.transaction_split import TransactionSplit
from app.models.transfer_rule import TransferRule
from tests.systeme.agent_edits_support import account, make_token, transaction

pytestmark = pytest.mark.usefixtures("frozen_clock")


@pytest.fixture
def agent(client):
    return make_token(client)


def _category(db, name="Courses", type_="depense"):
    row = Category(name=name, type=type_)
    db.add(row)
    db.commit()
    return row


def _changes(session, entity=None):
    rows = session.query(AgentEditChange).all()
    return {(c.entity, c.row_id): c for c in rows if entity in (None, c.entity)}


def test_correcting_a_transaction_updates_balances_and_journals_before_and_after(client, db_session, fresh_db, agent):
    courant = account(db_session)
    first = transaction(db_session, courant, 10.0, day=3)
    last = transaction(db_session, courant, 5.0, day=8)
    category = _category(db_session)
    response = client.patch(f"/agent-edits/transactions/{first.id}", headers=agent,
                            json={"amount": 12.5, "category_id": category.id, "note": "corrigé"})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["touched_transactions"] == 1
    fields = {f["field"]: (f["before"], f["after"]) for f in body["changes"][0]["fields"]}
    assert fields == {"amount": (10.0, 12.5), "category_id": (None, "Courses"), "note": (None, "corrigé")}
    with fresh_db() as s:
        assert s.get(Transaction, first.id).amount == 12.5
        assert s.get(Transaction, last.id).running_balance == -17.5
        edit = s.query(AgentEdit).one()
        assert (edit.id, edit.action, edit.token_name) == (body["id"], "transaction_updated", "Claude Code")
        change = _changes(s)[("transactions", first.id)]
        assert change.before["amount"] == 10.0
        assert change.after["amount"] == 12.5


@pytest.mark.parametrize("body", [
    {"merchant": "AUTRE LIBELLE"}, {"recurring_transaction_id": 1}, {"is_transfer_ignored": True}, {"inconnu": 1},
    {"amount": None}, {"date": None}, {"type": None}, {},
])
def test_forbidden_unknown_or_null_fields_are_refused(client, db_session, fresh_db, agent, body):
    tx = transaction(db_session, account(db_session), 10.0)
    assert client.patch(f"/agent-edits/transactions/{tx.id}", headers=agent, json=body).status_code == 422
    with fresh_db() as s:
        assert s.get(Transaction, tx.id).merchant == "CARREFOUR CITY"
        assert s.query(AgentEdit).count() == 0


def test_initial_balance_is_out_of_reach(client, db_session, fresh_db, agent):
    courant = account(db_session)
    initial = transaction(db_session, courant, 100.0, day=1, type_="Solde Initial")
    tx = transaction(db_session, courant, 10.0)
    category = _category(db_session)
    assert client.patch(f"/agent-edits/transactions/{initial.id}", headers=agent, json={"amount": 5}).status_code == 422
    assert client.patch(f"/agent-edits/transactions/{tx.id}", headers=agent, json={"type": "Solde Initial"}).status_code == 422
    bulk = {"ids": [initial.id, tx.id], "category_id": category.id}
    assert client.patch("/agent-edits/transactions", headers=agent, json=bulk).status_code == 422
    with fresh_db() as s:
        assert s.get(Transaction, initial.id).amount == 100.0
        assert s.get(Transaction, tx.id).category_id is None


def test_unknown_ids_are_refused_without_writing(client, db_session, fresh_db, agent):
    tx = transaction(db_session, account(db_session), 10.0)
    url = "/agent-edits/transactions"
    assert client.patch(f"{url}/999", headers=agent, json={"note": "x"}).status_code == 404
    assert client.patch(f"{url}/{tx.id}", headers=agent, json={"tag_ids": [99]}).status_code == 404
    assert client.patch(f"{url}/{tx.id}", headers=agent, json={"category_id": 99}).status_code == 404
    assert client.patch(f"{url}/{tx.id}", headers=agent, json={"merchant_id": 99}).status_code == 404
    assert client.patch(url, headers=agent, json={"ids": [tx.id, 999], "category_id": _category(db_session).id}).status_code == 404
    with fresh_db() as s:
        assert s.get(Transaction, tx.id).category_id is None
        assert s.query(AgentEdit).count() == 0


def test_bulk_correction_journals_every_row(client, db_session, fresh_db, agent):
    courant = account(db_session)
    ids = [transaction(db_session, courant, 10.0, day=d).id for d in (2, 3, 4)]
    category, tag = _category(db_session), Tag(name="Vacances")
    db_session.add(tag)
    db_session.commit()
    body = {"ids": ids, "category_id": category.id, "tag_ids": [tag.id]}
    result = client.patch("/agent-edits/transactions", headers=agent, json=body).json()
    assert result["touched_transactions"] == 3
    with fresh_db() as s:
        assert {t.category_id for t in s.query(Transaction)} == {category.id}
        assert all(c.after["tags"] == [tag.id] and c.before["tags"] == [] for c in _changes(s).values())
    for refused in ({"ids": ids}, {"ids": ids, "type": "Entree"}, {"ids": ids, "amount": 3}, {"ids": [], "category_id": category.id}):
        assert client.patch("/agent-edits/transactions", headers=agent, json=refused).status_code == 422


def test_recategorising_a_split_expense_journals_the_lost_split(client, db_session, fresh_db, agent):
    a, b, c = (_category(db_session, n) for n in ("A", "B", "C"))
    tx = transaction(db_session, account(db_session), 10.0, category_id=a.id)
    tx.splits = [TransactionSplit(category_id=a.id, amount=6.0), TransactionSplit(category_id=b.id, amount=4.0)]
    db_session.commit()
    client.patch(f"/agent-edits/transactions/{tx.id}", headers=agent, json={"category_id": c.id})
    with fresh_db() as s:
        change = _changes(s)[("transactions", tx.id)]
        assert [p["amount"] for p in change.before["splits"]] == [6.0, 4.0]
        assert change.after["splits"] == []


def test_new_merchant_journals_past_transactions_it_captures(client, db_session, fresh_db, agent):
    courant = account(db_session)
    tx = transaction(db_session, courant, 10.0)
    other = transaction(db_session, courant, 10.0, merchant="SNCF")
    result = client.post("/agent-edits/merchants", headers=agent, json={"name": "Carrefour", "aliases": ["CARREFOUR CITY"]}).json()
    assert result["touched_transactions"] == 1
    merchant_id = next(c["row_id"] for c in result["changes"] if c["entity"] == "merchants")
    with fresh_db() as s:
        assert s.get(Transaction, tx.id).merchant_id == merchant_id
        assert set(_changes(s, "transactions")) == {("transactions", tx.id)}
        assert len(_changes(s, "merchant_aliases")) == 1
    result = client.post(f"/agent-edits/merchants/{merchant_id}/aliases", headers=agent, json={"label": "SNCF"}).json()
    assert result["touched_transactions"] == 1
    with fresh_db() as s:
        assert s.get(Transaction, other.id).merchant_id == merchant_id


def test_applying_rules_journals_types_balances_and_created_merchants(client, db_session, fresh_db, agent):
    courant = account(db_session)
    tx = transaction(db_session, courant, 10.0, merchant="REMB AMELI")
    client.post("/agent-edits/categorization-rules", headers=agent,
                json={"pattern": "ameli", "transaction_type": "Entree", "merchant_name": "Ameli"})
    result = client.post("/agent-edits/categorization-rules/apply", headers=agent).json()
    assert result["touched_transactions"] == 1
    with fresh_db() as s:
        row = s.get(Transaction, tx.id)
        assert (row.type, row.running_balance) == ("Entree", 10.0)
        assert s.query(Merchant).one().name == "Ameli"
        edit = s.get(AgentEdit, result["id"])
        assert {c.entity for c in s.query(AgentEditChange).filter_by(edit_id=edit.id)} == {"transactions", "merchants"}


def test_automatic_transfer_link_is_journaled_on_both_sides(client, db_session, fresh_db, agent):
    courant, livret, pea = account(db_session), account(db_session, "Livret", "epargne"), account(db_session, "PEA", "investissement")
    db_session.add_all([TransferRule(source_account_id=courant.id, dest_account_id=livret.id, is_active=True),
                        TransferRule(source_account_id=courant.id, dest_account_id=pea.id, is_active=True)])
    sortie, entree = transaction(db_session, courant, 99.0), transaction(db_session, livret, 100.0, type_="Entree")
    to_pea = transaction(db_session, courant, 49.0, day=7)
    deposit = InvestmentTransaction(account_id=pea.id, date=to_pea.date, type="versement", amount=50.0, original_amount=50.0, currency="EUR")
    db_session.add(deposit)
    db_session.commit()
    result = client.patch(f"/agent-edits/transactions/{sortie.id}", headers=agent, json={"amount": 100.0}).json()
    assert result["touched_transactions"] == 2
    client.patch(f"/agent-edits/transactions/{to_pea.id}", headers=agent, json={"amount": 50.0})
    with fresh_db() as s:
        assert s.get(Transaction, entree.id).linked_transaction_id == sortie.id
        assert ("transactions", entree.id) in _changes(s)
        assert ("investment_transactions", deposit.id) in _changes(s)


def test_catalogue_edits(client, db_session, fresh_db, agent):
    created = client.post("/agent-edits/categories", headers=agent, json={"name": "Animaux", "type": "depense"}).json()
    category_id = created["changes"][0]["row_id"]
    assert client.patch(f"/agent-edits/categories/{category_id}", headers=agent, json={"name": "Chats"}).status_code == 200
    assert client.post("/agent-edits/categories", headers=agent, json={"name": "Chats", "type": "depense"}).status_code == 409
    tag_id = client.post("/agent-edits/tags", headers=agent, json={"name": "Perso"}).json()["changes"][0]["row_id"]
    assert client.patch(f"/agent-edits/tags/{tag_id}", headers=agent, json={"archived": True}).status_code == 200
    merchant_id = client.post("/agent-edits/merchants", headers=agent, json={"name": "Zara"}).json()["changes"][0]["row_id"]
    assert client.patch(f"/agent-edits/merchants/{merchant_id}", headers=agent, json={"category_id": category_id}).status_code == 200
    rule = client.post("/agent-edits/categorization-rules", headers=agent, json={"pattern": "zara", "category_id": category_id}).json()
    rule_id = rule["changes"][0]["row_id"]
    assert client.patch(f"/agent-edits/categorization-rules/{rule_id}", headers=agent, json={"priority": 5}).status_code == 200
    for path in ("categories", "tags", "merchants"):
        assert client.post(f"/agent-edits/{path}", headers=agent, json={"name": "x", "type": "depense", "pirate": 1}).status_code == 422
        assert client.patch(f"/agent-edits/{path}/999", headers=agent, json={"name": "x"}).status_code == 404
    with fresh_db() as s:
        assert s.query(Category).one().name == "Chats"
        assert s.query(Tag).one().archived is True
        assert s.query(Merchant).one().category_id == category_id
        assert s.query(CategorizationRule).one().priority == 5
        assert s.query(AgentEdit).count() == 8


def test_dry_run_tells_the_effect_and_writes_nothing(client, db_session, fresh_db, agent):
    tx = transaction(db_session, account(db_session), 10.0)
    result = client.post("/agent-edits/merchants?dry_run=true", headers=agent, json={"name": "Carrefour", "aliases": ["CARREFOUR CITY"]}).json()
    assert (result["id"], result["dry_run"], result["touched_transactions"]) == (None, True, 1)
    with fresh_db() as s:
        assert s.query(Merchant).count() == s.query(MerchantAlias).count() == s.query(AgentEdit).count() == 0
        assert s.get(Transaction, tx.id).merchant_id is None


def test_an_action_touching_too_many_transactions_is_cancelled(client, db_session, fresh_db, agent, monkeypatch):
    from app.services.systeme.agent_edits import recorder

    monkeypatch.setattr(recorder, "MAX_TRANSACTIONS", 2)
    courant = account(db_session)
    for day in (2, 3, 4):
        transaction(db_session, courant, 10.0, day=day)
    response = client.post("/agent-edits/merchants", headers=agent, json={"name": "Carrefour", "aliases": ["CARREFOUR CITY"]})
    assert response.status_code == 422
    assert "3" in response.json()["detail"]
    with fresh_db() as s:
        assert s.query(Merchant).count() == s.query(AgentEdit).count() == 0


def test_no_effect_no_journal_entry(client, db_session, fresh_db, agent):
    tx = transaction(db_session, account(db_session), 10.0)
    result = client.patch(f"/agent-edits/transactions/{tx.id}", headers=agent, json={"amount": 10.0}).json()
    assert (result["id"], result["changes"]) == (None, [])
    with fresh_db() as s:
        assert s.query(AgentEdit).count() == 0


def test_journal_failure_cancels_the_edit_itself(client, db_session, fresh_db, agent, monkeypatch):
    from app.repositories.systeme import agent_edits as repo

    def broken(*_args, **_kwargs):
        raise RuntimeError("disque plein")

    monkeypatch.setattr(repo, "add_edit", broken)
    tx = transaction(db_session, account(db_session), 10.0)
    assert client.patch(f"/agent-edits/transactions/{tx.id}", headers=agent, json={"amount": 99.0}).status_code == 500
    with fresh_db() as s:
        assert s.get(Transaction, tx.id).amount == 10.0


def test_foreign_currency_correction_keeps_the_entered_amount(client, db_session, fresh_db, agent, monkeypatch):
    from app.services.comptes import exchange_rates

    async def rate(_day, _currency):
        return 1.25

    monkeypatch.setattr(exchange_rates, "fetch_historical_rate", rate)
    tx = transaction(db_session, account(db_session), 10.0)
    response = client.patch(f"/agent-edits/transactions/{tx.id}", headers=agent, json={"amount": 50.0, "currency": "USD"})
    assert response.status_code == 200, response.text
    with fresh_db() as s:
        row = s.get(Transaction, tx.id)
        assert (row.amount, row.original_amount, row.currency, row.running_balance) == (40.0, 50.0, "USD", -40.0)


def test_failed_transfer_matching_does_not_lose_the_correction(client, db_session, fresh_db, agent, monkeypatch):
    """Le rapprochement automatique annule son propre travail en cas d'échec, pas la correction déjà faite."""
    from app.services.budget import transfers

    async def broken(db, **_kwargs):
        db.query(Transaction).first()  # échec en cours de travail, transaction ouverte
        raise RuntimeError("taux indisponibles")

    monkeypatch.setattr(transfers, "apply_rules", broken)
    tx = transaction(db_session, account(db_session), 10.0)
    result = client.patch(f"/agent-edits/transactions/{tx.id}", headers=agent, json={"amount": 12.0}).json()
    with fresh_db() as s:
        assert s.get(Transaction, tx.id).amount == 12.0
        assert s.get(AgentEdit, result["id"]) is not None


def test_agent_changes_a_category_group_and_the_journal_shows_its_name(client, db_session, fresh_db, agent):
    group = CategoryGroup(name="Loisirs")
    category = _category(db_session)
    db_session.add(group)
    db_session.commit()
    url = f"/agent-edits/categories/{category.id}"

    result = client.patch(url, headers=agent, json={"group_id": group.id}).json()
    assert [(f["field"], f["before"], f["after"]) for f in result["changes"][0]["fields"]] == [("group_id", None, "Loisirs")]
    assert client.patch(url, headers=agent, json={"group_id": 99}).status_code == 404
    with fresh_db() as s:
        assert s.get(Category, category.id).group == "Loisirs"
