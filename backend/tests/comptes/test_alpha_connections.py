"""Connexions banque, Bitcoin et Coinbase : version alpha, désactivées tant que l'utilisateur ne les active pas."""
import pytest

from app.db.system_settings import get_setting
from app.models.account_connection import AccountConnection
from app.models.bank_connection import BankLink
from app.services.comptes import alpha_connections, crypto_sync
from app.services.comptes.banking import background
from app.services.comptes.banking import links as link_service
from tests.comptes.banking_fakes import connected_session, make_account, sync

pytestmark = pytest.mark.usefixtures("frozen_clock")

BLOCKED_ROUTES = [
    ("PUT", "/connections/1", {"provider": "bitcoin_xpub", "credentials": {"xpub": "x"}}),
    ("POST", "/connections/1/sync", None),
    ("PUT", "/banking/settings", {"app_id": "app-9", "current_password": "admin"}),
    ("GET", "/banking/aspsps", None),
    ("POST", "/banking/authorize", {"aspsp_name": "Banque Démo", "country": "FR"}),
    ("POST", "/banking/sessions", {"code": "c", "state": "s"}),
    ("PUT", "/banking/links/1", {"session_id": 1, "account_uid": "uid-1"}),
    ("POST", "/banking/links/1/sync", None),
]


def test_connections_are_disabled_by_default(client):
    response = client.get("/connections/settings")
    assert response.status_code == 200
    assert response.json() == {"enabled": False}


def test_setting_is_saved_and_can_be_turned_off_again(client, fresh_db):
    assert client.put("/connections/settings", json={"enabled": True}).json() == {"enabled": True}
    with fresh_db() as s:
        assert alpha_connections.is_enabled(s) is True
    assert client.put("/connections/settings", json={"enabled": False}).json() == {"enabled": False}
    with fresh_db() as s:
        assert alpha_connections.is_enabled(s) is False


@pytest.mark.parametrize(("method", "path", "body"), BLOCKED_ROUTES)
def test_connecting_and_syncing_are_refused_while_disabled(client, fresh_db, method, path, body):
    response = client.request(method, path, json=body)
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "alpha_connections_disabled"
    with fresh_db() as s:
        assert get_setting(s, "banking.app_id") is None
        assert s.query(AccountConnection).count() == 0


def test_existing_connection_can_still_be_listed_and_removed_while_disabled(client, db_session, fresh_db):
    account = make_account(db_session)
    db_session.add(AccountConnection(account_id=account.id, provider="coinbase", secret="x", hint="…"))
    db_session.commit()
    assert [c["account_id"] for c in client.get("/connections").json()] == [account.id]
    assert client.delete(f"/connections/{account.id}").status_code == 204
    with fresh_db() as s:
        assert s.query(AccountConnection).count() == 0


@sync
async def test_background_crypto_sync_is_paused_while_disabled(db_session, monkeypatch):
    account = make_account(db_session)
    db_session.add(AccountConnection(account_id=account.id, provider="coinbase", secret="x", hint="…"))
    db_session.commit()
    synced = []

    async def record(_db, account_id):
        synced.append(account_id)

    monkeypatch.setattr(crypto_sync, "sync_account", record)
    await crypto_sync.sync_due_connections(db_session)
    assert synced == []
    alpha_connections.set_enabled(db_session, True)
    await crypto_sync.sync_due_connections(db_session)
    assert synced == [account.id]


@sync
async def test_background_bank_sync_is_paused_and_links_kept_while_disabled(db_session, fake_bank):
    session = await connected_session(db_session, fake_bank)
    account = make_account(db_session)
    link_service.link_account(db_session, account.id, session.id, "uid-1")
    fake_bank.set_balance("uid-1", 0.0)
    alpha_connections.set_enabled(db_session, False)
    await background.run_banking_step(db_session)
    assert fake_bank.calls("GET", "/accounts/uid-1/transactions") == []
    assert db_session.query(BankLink).count() == 1
    alpha_connections.set_enabled(db_session, True)
    await background.run_banking_step(db_session)
    assert len(fake_bank.calls("GET", "/accounts/uid-1/transactions")) == 1
