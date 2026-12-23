"""Faux serveur Enable Banking (`make fake-banking`) : parcours complet de Numera contre lui, sans réseau (ASGI)."""
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from app.models.transaction import Transaction
from app.services.comptes.banking import config as banking_config
from app.services.comptes.banking import links as link_service
from app.services.comptes.banking import sessions as session_service
from app.services.comptes.banking import sync as sync_service
from scripts.dev import fake_enable_banking as fake_server
from tests.clock import FROZEN_NOW
from tests.comptes.banking_fakes import RSA_KEY, make_account, sync

pytestmark = pytest.mark.usefixtures("frozen_clock")


@pytest.fixture
def served(monkeypatch, fake_bank):
    """Remplace le faux en mémoire par le faux serveur, qui vérifie le JWT avec la clé publique de la paire de test."""
    app = fake_server.create_app(RSA_KEY.public_key(), today=FROZEN_NOW.date())
    monkeypatch.setattr(banking_config, "TRANSPORT", httpx.ASGITransport(app=app))
    return app


@sync
async def test_full_journey_against_the_fake_server(db_session, served):
    banks = await session_service.list_aspsps(db_session, "FR")
    assert "Banque Démo" in [b.name for b in banks]

    url = await session_service.authorize(db_session, "Banque Démo", "FR")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=served), base_url="http://fake") as browser:
        consent = await browser.get(urlparse(url).path + "?" + urlparse(url).query)
    assert consent.status_code == 302
    back = parse_qs(urlparse(consent.headers["location"]).query)
    assert consent.headers["location"].startswith("https://numera.test/banking/callback?")

    session = await session_service.complete_session(db_session, back["code"][0], back["state"][0])
    assert [a.uid for a in session.accounts] == ["fake-courant", "fake-livret"]

    account = make_account(db_session)
    link_service.link_account(db_session, account.id, session.id, "fake-courant")
    link = await sync_service.sync_link(db_session, account.id)

    assert link.last_error is None
    assert link.balance_gap is None  # pagination suivie jusqu'au bout : solde final = solde de la banque
    assert link.bank_balance == fake_server._balance("fake-courant")
    assert link.last_imported == len(fake_server._COURANT) + 1  # + Solde Initial
    last = db_session.query(Transaction).filter_by(account_id=account.id).order_by(Transaction.date.desc()).first()
    assert last.running_balance == pytest.approx(fake_server._balance("fake-courant"))


@sync
async def test_fake_server_rejects_a_token_signed_by_another_key(db_session, monkeypatch, fake_bank):
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    monkeypatch.setattr(banking_config, "TRANSPORT",
                        httpx.ASGITransport(app=fake_server.create_app(other.public_key(), today=FROZEN_NOW.date())))
    from app.core.errors import ExternalServiceError
    with pytest.raises(ExternalServiceError):
        await session_service.list_aspsps(db_session, "FR")


@sync
async def test_fake_server_can_simulate_an_expired_session(db_session, monkeypatch, fake_bank):
    app = fake_server.create_app(RSA_KEY.public_key(), today=FROZEN_NOW.date(), error="EXPIRED_SESSION")
    monkeypatch.setattr(banking_config, "TRANSPORT", httpx.ASGITransport(app=app))
    url = await session_service.authorize(db_session, "Banque Démo", "FR")
    params = parse_qs(urlparse(url).query)
    session = await session_service.complete_session(db_session, params["code"][0], params["state"][0])
    account = make_account(db_session)
    link_service.link_account(db_session, account.id, session.id, "fake-livret")
    link = await sync_service.sync_link(db_session, account.id)
    assert link.last_error is not None
    assert session_service.list_sessions(db_session)[0].status == "expired"


def test_dev_key_is_created_once(tmp_path):
    path = tmp_path / "key.pem"
    first = fake_server.load_or_create_key(path)
    again = fake_server.load_or_create_key(path)
    assert first.private_numbers() == again.private_numbers()
    assert oct(path.stat().st_mode)[-3:] == "600"
