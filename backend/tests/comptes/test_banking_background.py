"""Tâche de fond de la synchro bancaire : chaque lien au plus toutes les 8 h, alertes d'expiration une seule fois."""
from datetime import timedelta

import pytest

from app.models.bank_connection import BankLink, BankSession
from app.services.comptes.banking import background
from app.services.comptes.banking import links as link_service
from tests.clock import FROZEN_NOW
from tests.comptes.banking_fakes import connected_session, make_account, sync

pytestmark = pytest.mark.usefixtures("frozen_clock")


async def _linked(db, fake):
    read = await connected_session(db, fake)
    account = make_account(db)
    link_service.link_account(db, account.id, read.id, "uid-1")
    fake.set_balance("uid-1", 0.0)
    return read


def _reads(fake):
    return len(fake.calls("GET", "/accounts/uid-1/transactions"))


@sync
async def test_links_are_synced_at_most_every_8_hours(db_session, frozen_clock, fake_bank):
    await _linked(db_session, fake_bank)
    await background.sync_due_bank_links(db_session)
    assert _reads(fake_bank) == 1
    frozen_clock.tick(timedelta(hours=7, minutes=59))
    await background.sync_due_bank_links(db_session)
    assert _reads(fake_bank) == 1
    frozen_clock.tick(timedelta(minutes=2))
    await background.sync_due_bank_links(db_session)
    assert _reads(fake_bank) == 2
    # Lecture d'arrière-plan : aucun en-tête PSU (quota de la banque)
    assert "Psu-Ip-Address" not in fake_bank.calls("GET", "/accounts/uid-1/transactions")[-1].headers


@sync
async def test_failed_attempt_also_waits_8_hours(db_session, frozen_clock, fake_bank):
    await _linked(db_session, fake_bank)
    fake_bank.errors[("GET", "/accounts/uid-1/transactions")] = (429, "ASPSP_RATE_LIMIT_EXCEEDED")
    await background.sync_due_bank_links(db_session)
    frozen_clock.tick(timedelta(hours=1))
    await background.sync_due_bank_links(db_session)
    assert _reads(fake_bank) == 1


@sync
async def test_inactive_sessions_are_skipped(db_session, fake_bank):
    read = await _linked(db_session, fake_bank)
    db_session.get(BankSession, read.id).status = "revoked"
    db_session.commit()
    await background.sync_due_bank_links(db_session)
    assert _reads(fake_bank) == 0
    assert db_session.query(BankLink).one().last_sync_at is None


@sync
async def test_session_past_its_validity_is_skipped_and_marked_expired(db_session, fake_bank):
    read = await _linked(db_session, fake_bank)
    db_session.get(BankSession, read.id).valid_until = FROZEN_NOW - timedelta(hours=1)
    db_session.commit()
    await background.sync_due_bank_links(db_session)
    assert _reads(fake_bank) == 0


# --- Alertes d'expiration ---

@pytest.fixture
def sent(monkeypatch):
    messages: list[tuple[str, str]] = []

    async def fake_send_all(channels, title, body, priority="default", url=None):
        messages.append((title, body))
        return ["ntfy"]

    monkeypatch.setattr(background, "enabled_channels", lambda db: ["canal"])
    monkeypatch.setattr(background, "send_all", fake_send_all)
    return messages


@sync
async def test_expiry_warning_is_sent_once_within_7_days(db_session, frozen_clock, fake_bank, sent):
    read = await _linked(db_session, fake_bank)
    session = db_session.get(BankSession, read.id)
    session.valid_until = FROZEN_NOW + timedelta(days=8)
    db_session.commit()
    await background.notify_session_expiry(db_session)
    assert sent == []
    frozen_clock.tick(timedelta(days=1, hours=1))
    await background.notify_session_expiry(db_session)
    await background.notify_session_expiry(db_session)
    assert len(sent) == 1
    assert "Banque Démo" in sent[0][1]


@sync
async def test_expired_alert_is_sent_once(db_session, frozen_clock, fake_bank, sent):
    read = await _linked(db_session, fake_bank)
    db_session.get(BankSession, read.id).valid_until = FROZEN_NOW + timedelta(days=2)
    db_session.commit()
    await background.notify_session_expiry(db_session)  # avertissement
    frozen_clock.tick(timedelta(days=3))
    await background.notify_session_expiry(db_session)  # expirée
    await background.notify_session_expiry(db_session)
    assert len(sent) == 2
    assert db_session.get(BankSession, read.id).status == "expired"


@sync
async def test_session_expired_by_the_bank_is_also_announced(db_session, fake_bank, sent):
    read = await _linked(db_session, fake_bank)
    db_session.get(BankSession, read.id).status = "expired"
    db_session.commit()
    await background.notify_session_expiry(db_session)
    assert len(sent) == 1


@sync
async def test_alert_follows_notification_language(db_session, fake_bank, sent):
    from app.core.i18n import get_language
    from app.db.system_settings import set_setting
    set_setting(db_session, "notify.language", "en")
    read = await _linked(db_session, fake_bank)
    db_session.get(BankSession, read.id).status = "expired"
    db_session.commit()
    await background.notify_session_expiry(db_session)
    assert sent[0][0] == "Bank access expired"
    assert get_language() == "fr"  # la langue de la tâche de fond est rétablie


@sync
async def test_undelivered_alert_is_retried(db_session, monkeypatch, fake_bank):
    read = await _linked(db_session, fake_bank)
    db_session.get(BankSession, read.id).status = "expired"
    db_session.commit()
    monkeypatch.setattr(background, "enabled_channels", lambda db: [])
    await background.notify_session_expiry(db_session)
    assert db_session.get(BankSession, read.id).expired_notified_at is None


@sync
async def test_background_step_runs_sync_then_alerts(db_session, monkeypatch, fake_bank):
    calls = []

    async def fake_sync(db):
        calls.append("sync")

    async def fake_notify(db):
        calls.append("notify")

    monkeypatch.setattr(background, "sync_due_bank_links", fake_sync)
    monkeypatch.setattr(background, "notify_session_expiry", fake_notify)
    await background.run_banking_step(db_session)
    assert calls == ["sync", "notify"]
