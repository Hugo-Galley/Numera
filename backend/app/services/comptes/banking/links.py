"""Liens entre un compte bancaire d'une session et un compte Numera (`courant` ou `epargne`), un pour un."""
from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleError, NotFoundError
from app.core.i18n import tr
from app.core.time import utcnow_naive
from app.domain.banking import iban_hint, session_status
from app.models.bank_connection import BankLink, BankSession
from app.repositories.comptes import accounts as account_repo
from app.repositories.comptes import banking as repo
from app.schemas.banking import BankLinkRead
from app.services.budget.recurring import skip_past_occurrences
from app.services.comptes.banking.sessions import account_of

LINKABLE_TYPES = ("courant", "epargne")


def to_read(link: BankLink, session: BankSession | None) -> BankLinkRead:
    account = account_of(session, link.account_uid) if session else None
    return BankLinkRead(
        account_id=link.account_id, session_id=link.session_id, account_uid=link.account_uid,
        aspsp_name=session.aspsp_name if session else "", iban_hint=iban_hint((account or {}).get("iban")),
        valid_until=session.valid_until if session else None, last_sync_at=link.last_sync_at,
        last_error=link.last_error, last_imported=link.last_imported,
        last_merged=link.last_merged, bank_balance=link.bank_balance,
        balance_gap=link.balance_gap,
    )


def list_links(db: Session) -> list[BankLinkRead]:
    links = repo.list_links(db)
    sessions = repo.sessions_by_id(db, (link.session_id for link in links))
    return [to_read(link, sessions.get(link.session_id)) for link in links]


def link_account(db: Session, account_id: int, session_id: int, account_uid: str) -> BankLinkRead:
    account = account_repo.get(db, account_id)
    if account is None:
        raise NotFoundError(tr("errors.account_not_found"))
    if account.type not in LINKABLE_TYPES:
        raise BusinessRuleError(tr("errors.banking_link_account_type"))
    session = repo.get_session(db, session_id)
    if session is None:
        raise NotFoundError(tr("errors.banking_session_not_found"))
    if session_status(session.status, session.valid_until, utcnow_naive()) != "active":
        raise BusinessRuleError(tr("errors.banking_session_inactive"))
    if account_of(session, account_uid) is None:
        raise BusinessRuleError(tr("errors.banking_account_unknown"))
    taken = repo.link_by_uid(db, account_uid)
    if taken is not None and taken.account_id != account_id:
        raise BusinessRuleError(tr("errors.banking_account_already_linked"))
    link = repo.link_by_account(db, account_id)
    if link is None:
        link = BankLink(account_id=account_id, session_id=session_id, account_uid=account_uid)
        repo.add(db, link)
    elif (link.session_id, link.account_uid) != (session_id, account_uid):
        # Autre compte bancaire : repart en premier passage (fenêtre de lecture, Solde Initial)
        link.session_id, link.account_uid = session_id, account_uid
        link.synced_until = link.last_sync_at = link.last_error = None
        link.last_imported, link.bank_balance, link.balance_gap = 0, None, None
    db.commit()
    return to_read(link, session)


def unlink_account(db: Session, account_id: int) -> None:
    link = repo.link_by_account(db, account_id)
    if link is None:
        raise NotFoundError(tr("errors.banking_link_not_found"))
    repo.delete(db, link)
    skip_past_occurrences(db, account_id)
    db.commit()
