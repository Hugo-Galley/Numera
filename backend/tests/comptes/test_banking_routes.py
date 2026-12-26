"""Routes /banking : réglages (secret jamais renvoyé, mot de passe exigé), consentement, liens et synchro."""
from datetime import timedelta

import pytest

from app.db.system_settings import get_secret_setting, get_setting, set_setting
from app.models.bank_connection import BankLink, BankSession
from tests.clock import FROZEN_NOW
from tests.comptes.banking_fakes import PEM, make_account, tx_row

pytestmark = pytest.mark.usefixtures("frozen_clock", "alpha_connections_on")


# --- Réglages ---

def test_settings_never_return_the_private_key(client, db_session, fake_bank):
    response = client.get("/banking/settings")
    assert response.status_code == 200
    assert response.json() == {"app_id": "app-0001", "has_private_key": True,
                               "redirect_url": "https://numera.test/banking/callback", "configured": True}
    assert "BEGIN" not in response.text


def test_settings_unconfigured(client):
    assert client.get("/banking/settings").json() == {"app_id": None, "has_private_key": False, "redirect_url": "",
                                                      "configured": False}


def test_put_settings_requires_current_password(client, db_session, fresh_db):
    response = client.put("/banking/settings", json={"app_id": "app-9", "private_key": PEM})
    assert response.status_code == 400
    response = client.put("/banking/settings", json={"app_id": "app-9", "private_key": PEM, "current_password": "faux"})
    assert response.status_code == 400
    with fresh_db() as s:
        assert get_setting(s, "banking.app_id") is None


def test_put_settings_encrypts_the_key_and_keeps_it_when_omitted(client, db_session, fresh_db, fake_bank):
    set_setting(db_session, "notify.public_url", "https://numera.test/")
    db_session.commit()
    response = client.put("/banking/settings", json={"app_id": " app-9 ", "private_key": PEM,
                                                     "current_password": "admin"})
    assert response.status_code == 200
    assert response.json() == {"app_id": "app-9", "has_private_key": True,
                               "redirect_url": "https://numera.test/banking/callback", "configured": True}
    assert "BEGIN" not in response.text
    with fresh_db() as s:
        assert "BEGIN" not in get_setting(s, "banking.private_key")  # chiffrée au repos
        assert get_secret_setting(s, "banking.private_key") == PEM.strip()
    response = client.put("/banking/settings", json={"app_id": "app-10", "current_password": "admin"})
    assert response.json()["has_private_key"] is True


def test_put_settings_rejects_unreadable_key(client, fresh_db):
    response = client.put("/banking/settings", json={"app_id": "app-9", "private_key": "-----BEGIN nope",
                                                     "current_password": "admin"})
    assert response.status_code == 422
    with fresh_db() as s:
        assert get_setting(s, "banking.private_key") is None


@pytest.mark.parametrize("payload", [{"private_key": PEM}, {}])
def test_put_settings_refused_by_enable_banking_keeps_the_old_ones(client, fresh_db, fake_bank, payload):
    """Identifiant d'une application et clé d'une autre : refusé à l'enregistrement, pas au choix de la banque."""
    fake_bank.errors[("GET", "/aspsps")] = (401, "HTTP_401")
    response = client.put("/banking/settings", json={"app_id": "app-9", "current_password": "admin", **payload})
    assert response.status_code == 422
    assert "clé privée" in response.json()["detail"]
    with fresh_db() as s:
        assert get_setting(s, "banking.app_id") == "app-0001"


def test_put_settings_are_saved_when_enable_banking_is_down(client, fresh_db, fake_bank):
    fake_bank.errors[("GET", "/aspsps")] = (503, "ASPSP_ERROR")
    response = client.put("/banking/settings", json={"app_id": "app-9", "current_password": "admin"})
    assert response.status_code == 200
    with fresh_db() as s:
        assert get_setting(s, "banking.app_id") == "app-9"


# --- Banques et consentement ---

def test_refused_credentials_are_explained(client, fake_bank):
    fake_bank.errors[("GET", "/aspsps")] = (401, "HTTP_401")
    response = client.get("/banking/aspsps", params={"country": "FR"})
    assert response.status_code == 422
    assert "clé privée" in response.json()["detail"]


def test_undeclared_redirect_url_is_explained(client, fresh_db, fake_bank):
    fake_bank.errors[("POST", "/auth")] = (422, "REDIRECT_URI_NOT_ALLOWED")
    response = client.post("/banking/authorize", json={"aspsp_name": "Banque Démo", "country": "FR"})
    assert response.status_code == 422
    assert "https://numera.test/banking/callback" in response.json()["detail"]
    with fresh_db() as s:
        assert s.query(BankSession).count() == 0


def test_aspsps_route(client, fake_bank):
    response = client.get("/banking/aspsps", params={"country": "FR"})
    assert response.status_code == 200
    assert response.json()[0]["name"] == "Banque Démo"
    assert client.get("/banking/aspsps", params={"country": "france"}).status_code == 422


def test_authorize_then_callback(client, db_session, fake_bank):
    response = client.post("/banking/authorize", json={"aspsp_name": "Banque Démo", "country": "FR"})
    assert response.status_code == 200
    state = response.json()["url"].split("state=")[1]
    response = client.post("/banking/sessions", json={"code": "c", "state": state})
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "active"
    assert body["accounts"][0] == {"uid": "uid-1", "name": "Compte courant", "iban_hint": "FR76…0143",
                                   "currency": "EUR", "linked_account_id": None}
    assert "FR7630004000031234567890143" not in response.text
    assert client.post("/banking/sessions", json={"code": "c", "state": state}).status_code == 422
    assert len(client.get("/banking/sessions").json()) == 1


def test_unknown_state_is_422(client, fake_bank):
    assert client.post("/banking/sessions", json={"code": "c", "state": "nope"}).status_code == 422


def _connect(client):
    url = client.post("/banking/authorize", json={"aspsp_name": "Banque Démo", "country": "FR"}).json()["url"]
    return client.post("/banking/sessions", json={"code": "c", "state": url.split("state=")[1]}).json()


# --- Liens ---

def test_link_sync_and_unlink(client, db_session, fresh_db, fake_bank):
    session = _connect(client)
    account = make_account(db_session)
    fake_bank.transactions["uid-1"] = [tx_row("r1", FROZEN_NOW.date() - timedelta(days=2), 25.0)]
    fake_bank.set_balance("uid-1", 75.0)

    response = client.put(f"/banking/links/{account.id}", json={"session_id": session["id"], "account_uid": "uid-1"})
    assert response.status_code == 200
    assert response.json()["iban_hint"] == "FR76…0143"

    response = client.post(f"/banking/links/{account.id}/sync",
                           headers={"X-Real-IP": "203.0.113.9", "User-Agent": "Firefox/140"})
    assert response.status_code == 200
    assert response.json()["last_imported"] == 2  # Solde Initial + la transaction
    request = fake_bank.calls("GET", "/accounts/uid-1/transactions")[-1]
    assert (request.headers["Psu-Ip-Address"], request.headers["Psu-User-Agent"]) == ("203.0.113.9", "Firefox/140")
    assert client.get("/banking/links").json()[0]["last_imported"] == 2

    assert client.delete(f"/banking/links/{account.id}").status_code == 204
    with fresh_db() as s:
        assert s.query(BankLink).count() == 0
    assert client.delete(f"/banking/links/{account.id}").status_code == 404


def test_link_refuses_investment_account(client, db_session, fresh_db, fake_bank):
    session = _connect(client)
    pea = make_account(db_session, "PEA", "investissement")
    response = client.put(f"/banking/links/{pea.id}", json={"session_id": session["id"], "account_uid": "uid-1"})
    assert response.status_code == 422
    with fresh_db() as s:
        assert s.query(BankLink).count() == 0


def test_delete_session(client, fresh_db, fake_bank):
    session = _connect(client)
    assert client.delete(f"/banking/sessions/{session['id']}").status_code == 204
    assert fake_bank.deleted == ["sess-1"]
    with fresh_db() as s:
        assert s.query(BankSession).count() == 0
