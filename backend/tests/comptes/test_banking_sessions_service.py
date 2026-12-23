"""Connexion bancaire : banques, consentement, sessions, renouvellement et liens de comptes (service, sans HTTP)."""
import json
from datetime import timedelta

import pytest

from app.core.errors import BusinessRuleError, ExternalServiceError, NotFoundError
from app.db.system_settings import set_setting
from app.models.bank_connection import BankLink, BankSession
from app.services.comptes.banking import links as link_service
from app.services.comptes.banking import sessions as session_service
from tests.clock import FROZEN_NOW
from tests.comptes.banking_fakes import connected_session, make_account, sync

pytestmark = pytest.mark.usefixtures("frozen_clock")


# --- Banques ---

@sync
async def test_aspsps_are_listed_and_cached(db_session, fake_bank):
    banks = await session_service.list_aspsps(db_session, "FR")
    again = await session_service.list_aspsps(db_session, "FR")
    assert [b.model_dump() for b in banks] == [b.model_dump() for b in again] == [{"name": "Banque Démo", "country": "FR", "logo": "https://logo.test/demo.png",
                               "maximum_consent_validity": 90 * 86400}]
    assert len(fake_bank.calls("GET", "/aspsps")) == 1


@sync
async def test_aspsps_need_configuration(db_session, fake_bank):
    set_setting(db_session, "banking.app_id", "")
    db_session.commit()
    with pytest.raises(BusinessRuleError):
        await session_service.list_aspsps(db_session, "FR")


@sync
async def test_aspsps_outage_is_an_external_error(db_session, fake_bank):
    fake_bank.errors[("GET", "/aspsps")] = (503, "ASPSP_ERROR")
    with pytest.raises(ExternalServiceError):
        await session_service.list_aspsps(db_session, "FR")


# --- Consentement ---

@sync
async def test_authorize_creates_pending_session_with_random_state(db_session, fake_bank):
    url = await session_service.authorize(db_session, "Banque Démo", "FR")
    body = json.loads(fake_bank.calls("POST", "/auth")[0].content)
    session = db_session.query(BankSession).one()
    assert url == f"https://bank.test/consent?state={body['state']}"
    assert session.status == "pending"
    assert session.state == body["state"]
    assert len(session.state) >= 32
    assert body["redirect_url"] == "https://numera.test/banking/callback"
    # validité = celle que permet la banque (90 j), sous le plafond de 180 j
    assert session.valid_until == FROZEN_NOW + timedelta(days=90)
    assert body["access"]["valid_until"].startswith((FROZEN_NOW + timedelta(days=90)).strftime("%Y-%m-%dT%H:%M"))


@sync
async def test_two_authorizations_get_different_states(db_session, fake_bank):
    await session_service.authorize(db_session, "Banque Démo", "FR")
    await session_service.authorize(db_session, "Banque Démo", "FR")
    states = {s.state for s in db_session.query(BankSession).all()}
    assert len(states) == 2


@sync
async def test_authorize_unknown_bank_writes_nothing(db_session, fake_bank):
    with pytest.raises(BusinessRuleError):
        await session_service.authorize(db_session, "Banque Inconnue", "FR")
    assert db_session.query(BankSession).count() == 0


@sync
async def test_authorize_needs_public_url(db_session, fake_bank):
    set_setting(db_session, "notify.public_url", "")
    db_session.commit()
    with pytest.raises(BusinessRuleError):
        await session_service.authorize(db_session, "Banque Démo", "FR")


@sync
async def test_authorize_refused_by_enable_banking_writes_nothing(db_session, fake_bank):
    fake_bank.errors[("POST", "/auth")] = (400, "WRONG_REQUEST_PARAMETERS")
    with pytest.raises(ExternalServiceError):
        await session_service.authorize(db_session, "Banque Démo", "FR")
    assert db_session.query(BankSession).count() == 0


@sync
async def test_complete_session_activates_it_and_consumes_state(db_session, fake_bank):
    read = await connected_session(db_session, fake_bank)
    assert read.status == "active"
    assert read.aspsp_name == "Banque Démo"
    assert [(a.uid, a.iban_hint, a.linked_account_id) for a in read.accounts] == [
        ("uid-1", "FR76…0143", None), ("uid-2", "FR76…0129", None)]
    session = db_session.get(BankSession, read.id)
    assert session.session_id == "sess-1"
    assert session.state is None
    assert json.loads(fake_bank.calls("POST", "/sessions")[0].content) == {"code": "code-1"}


@sync
async def test_unknown_or_reused_state_is_refused(db_session, fake_bank):
    with pytest.raises(BusinessRuleError):
        await session_service.complete_session(db_session, "code", "inconnu")
    await session_service.authorize(db_session, "Banque Démo", "FR")
    state = db_session.query(BankSession).one().state
    await session_service.complete_session(db_session, "code", state)
    with pytest.raises(BusinessRuleError):
        await session_service.complete_session(db_session, "code", state)
    assert fake_bank.sessions_created == 1


@sync
async def test_list_sessions_reports_expiry_and_links(db_session, fake_bank):
    read = await connected_session(db_session, fake_bank)
    account = make_account(db_session)
    link_service.link_account(db_session, account.id, read.id, "uid-2")
    sessions = session_service.list_sessions(db_session)
    assert [a.linked_account_id for a in sessions[0].accounts] == [None, account.id]
    db_session.get(BankSession, read.id).valid_until = FROZEN_NOW - timedelta(minutes=1)
    db_session.commit()
    assert session_service.list_sessions(db_session)[0].status == "expired"


@sync
async def test_delete_session_revokes_it_and_removes_links(db_session, fake_bank):
    read = await connected_session(db_session, fake_bank)
    account = make_account(db_session)
    link_service.link_account(db_session, account.id, read.id, "uid-1")
    await session_service.delete_session(db_session, read.id)
    assert fake_bank.deleted == ["sess-1"]
    assert db_session.query(BankSession).count() == 0
    assert db_session.query(BankLink).count() == 0


@sync
async def test_delete_session_still_works_when_bank_side_fails(db_session, fake_bank):
    read = await connected_session(db_session, fake_bank)
    fake_bank.errors[("DELETE", "/sessions/sess-1")] = (401, "EXPIRED_SESSION")
    await session_service.delete_session(db_session, read.id)
    assert db_session.query(BankSession).count() == 0
    with pytest.raises(NotFoundError):
        await session_service.delete_session(db_session, read.id)


# --- Renouvellement ---

@sync
async def test_renewal_moves_links_by_hash_then_iban_and_drops_old_session(db_session, fake_bank):
    old = await connected_session(db_session, fake_bank)
    courant, livret = make_account(db_session), make_account(db_session, "Livret", "epargne")
    link_service.link_account(db_session, courant.id, old.id, "uid-1")
    link_service.link_account(db_session, livret.id, old.id, "uid-2")
    db_session.query(BankLink).filter_by(account_id=courant.id).one().synced_until = FROZEN_NOW
    db_session.commit()
    # Nouveau consentement : nouveaux uid ; le livret a changé d'empreinte mais garde son IBAN
    fake_bank.accounts = [dict(fake_bank.accounts[0], uid="new-1"),
                          dict(fake_bank.accounts[1], uid="new-2", identification_hash="autre")]

    await session_service.authorize(db_session, "Banque Démo", "FR", renew_session_id=old.id)
    state = db_session.query(BankSession).filter_by(status="pending").one().state
    new = await session_service.complete_session(db_session, "code-2", state)

    links = {link.account_id: link for link in db_session.query(BankLink).all()}
    assert (links[courant.id].session_id, links[courant.id].account_uid) == (new.id, "new-1")
    assert (links[livret.id].session_id, links[livret.id].account_uid) == (new.id, "new-2")
    assert links[courant.id].synced_until == FROZEN_NOW  # l'historique déjà lu n'est pas relu en premier passage
    assert db_session.get(BankSession, old.id) is None
    assert fake_bank.deleted == ["sess-1"]


@sync
async def test_renewing_an_unknown_session_is_refused(db_session, fake_bank):
    with pytest.raises(NotFoundError):
        await session_service.authorize(db_session, "Banque Démo", "FR", renew_session_id=999)


# --- Liens ---

@sync
async def test_link_only_current_or_savings_accounts(db_session, fake_bank):
    read = await connected_session(db_session, fake_bank)
    pea = make_account(db_session, "PEA", "investissement")
    with pytest.raises(BusinessRuleError):
        link_service.link_account(db_session, pea.id, read.id, "uid-1")
    with pytest.raises(NotFoundError):
        link_service.link_account(db_session, 999, read.id, "uid-1")
    assert db_session.query(BankLink).count() == 0


@sync
async def test_link_needs_a_known_account_uid_of_an_active_session(db_session, fake_bank):
    read = await connected_session(db_session, fake_bank)
    account = make_account(db_session)
    with pytest.raises(BusinessRuleError):
        link_service.link_account(db_session, account.id, read.id, "uid-inconnu")
    with pytest.raises(NotFoundError):
        link_service.link_account(db_session, account.id, 999, "uid-1")
    db_session.get(BankSession, read.id).status = "revoked"
    db_session.commit()
    with pytest.raises(BusinessRuleError):
        link_service.link_account(db_session, account.id, read.id, "uid-1")


@sync
async def test_a_bank_account_feeds_a_single_numera_account(db_session, fake_bank):
    read = await connected_session(db_session, fake_bank)
    first, second = make_account(db_session), make_account(db_session, "Autre")
    link_service.link_account(db_session, first.id, read.id, "uid-1")
    with pytest.raises(BusinessRuleError):
        link_service.link_account(db_session, second.id, read.id, "uid-1")
    # Relier le même compte Numera à un autre compte bancaire remplace son lien (et repart en premier passage)
    db_session.query(BankLink).one().synced_until = FROZEN_NOW
    db_session.commit()
    link = link_service.link_account(db_session, first.id, read.id, "uid-2")
    assert (link.account_uid, link.iban_hint, link.aspsp_name) == ("uid-2", "FR76…0129", "Banque Démo")
    stored = db_session.query(BankLink).one()
    assert (stored.account_uid, stored.synced_until) == ("uid-2", None)


@sync
async def test_unlink_and_list_links(db_session, fake_bank):
    read = await connected_session(db_session, fake_bank)
    account = make_account(db_session)
    link_service.link_account(db_session, account.id, read.id, "uid-1")
    listed = link_service.list_links(db_session)
    assert [(link.account_id, link.last_imported, link.bank_balance, link.balance_gap) for link in listed] == [
        (account.id, 0, None, None)]
    assert listed[0].valid_until == FROZEN_NOW + timedelta(days=90)
    link_service.unlink_account(db_session, account.id)
    assert link_service.list_links(db_session) == []
    with pytest.raises(NotFoundError):
        link_service.unlink_account(db_session, account.id)


@sync
async def test_renewal_reaches_the_bank_without_holding_the_write_lock(db_session, fresh_db, fake_bank):
    """L'ancienne session est supprimée chez Enable Banking une fois les liens déplacés et validés."""
    from sqlalchemy import text

    old = await connected_session(db_session, fake_bank)
    account = make_account(db_session)
    link_service.link_account(db_session, account.id, old.id, "uid-1")
    await session_service.authorize(db_session, "Banque Démo", "FR", renew_session_id=old.id)
    state = db_session.query(BankSession).filter_by(status="pending").one().state
    seen: list[int] = []
    delete = fake_bank.deleted.append

    class Deleted(list):
        def append(self, session_id):
            with fresh_db() as other:
                other.execute(text("PRAGMA busy_timeout = 100"))
                other.execute(text("UPDATE accounts SET name = name"))
                other.commit()
                seen.append(other.query(BankLink).one().session_id)
            delete(session_id)
            super().append(session_id)

    fake_bank.deleted = Deleted()
    new = await session_service.complete_session(db_session, "code-2", state)
    assert seen == [new.id]
    assert fake_bank.deleted == ["sess-1"]
