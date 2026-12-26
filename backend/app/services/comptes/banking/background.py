"""Étape « synchro banques » de la tâche de fond : comptes liés relus au plus toutes les 8 h (≤ 3 lectures par jour,
sous le quota d'arrière-plan des banques), puis alertes ntfy / Telegram quand un accès expire bientôt ou a expiré."""
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import timedelta

from sqlalchemy.orm import Session

from app.core.i18n import format_date, get_language, set_language, tr
from app.core.logging import get_logger
from app.core.time import utcnow_naive
from app.domain.banking import session_status
from app.integrations.notifications import send_all
from app.models.bank_connection import BankSession
from app.repositories.comptes import banking as repo
from app.services.comptes import alpha_connections
from app.services.comptes.banking.sync import sync_link
from app.services.systeme.notifications import enabled_channels, load_settings

logger = get_logger(__name__)

SYNC_INTERVAL = timedelta(hours=8)
WARN_BEFORE = timedelta(days=7)


async def sync_due_bank_links(db: Session) -> None:
    now = utcnow_naive()
    for link in repo.due_links(db, now - SYNC_INTERVAL):
        session = repo.get_session(db, link.session_id)
        if session is None or session_status(session.status, session.valid_until, now) != "active":
            continue
        await sync_link(db, link.account_id)


@contextmanager
def _language(language: str) -> Iterator[None]:
    previous = get_language()
    set_language(language)
    try:
        yield
    finally:
        set_language(previous)


async def _send(db: Session, key: str, session: BankSession) -> bool:
    """True si au moins un canal a reçu l'alerte (sinon elle repartira au passage suivant)."""
    channels = enabled_channels(db)
    if not channels:
        return False
    with _language(load_settings(db).language):
        date = format_date(session.valid_until) if session.valid_until else ""
        title, body = tr(f"{key}_title"), tr(f"{key}_body", bank=session.aspsp_name, date=date)
    return bool(await send_all(channels, title, body, "high"))


async def notify_session_expiry(db: Session) -> None:
    """Une alerte quand l'accès expire dans moins de 7 jours, une autre quand il a expiré ; chacune une seule fois."""
    now = utcnow_naive()
    for session in repo.sessions_to_watch(db):
        status = session_status(session.status, session.valid_until, now)
        if status == "expired":
            session.status = "expired"
            if session.expired_notified_at is None and await _send(db, "notifications.banking_expired", session):
                session.expired_notified_at = now
        elif (session.valid_until is not None and session.expiry_warned_at is None
              and session.valid_until - now < WARN_BEFORE
              and await _send(db, "notifications.banking_expiring", session)):
            session.expiry_warned_at = now
        db.commit()


async def run_banking_step(db: Session) -> None:
    if not alpha_connections.is_enabled(db):
        return
    await sync_due_bank_links(db)
    await notify_session_expiry(db)
