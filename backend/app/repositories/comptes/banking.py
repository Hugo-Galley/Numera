from collections.abc import Iterable
from datetime import datetime

from sqlalchemy.orm import Session

from app.models.bank_connection import BankLink, BankSession
from app.models.transaction import Transaction


def add(db: Session, obj: BankSession | BankLink) -> None:
    db.add(obj)
    db.flush()


def delete(db: Session, obj: BankSession | BankLink) -> None:
    db.delete(obj)
    db.flush()


def get_session(db: Session, session_id: int) -> BankSession | None:
    return db.get(BankSession, session_id)


def pending_session_by_state(db: Session, state: str) -> BankSession | None:
    return (db.query(BankSession)
            .filter(BankSession.state == state, BankSession.status == "pending").first())


def list_sessions(db: Session) -> list[BankSession]:
    return db.query(BankSession).order_by(BankSession.id).all()


def sessions_by_id(db: Session, ids: Iterable[int]) -> dict[int, BankSession]:
    wanted = set(ids)
    if not wanted:
        return {}
    return {s.id: s for s in db.query(BankSession).filter(BankSession.id.in_(wanted)).all()}


def purge_pending_before(db: Session, before: datetime) -> None:
    """Consentements jamais menés à terme (l'utilisateur n'est pas revenu de sa banque)."""
    db.query(BankSession).filter(BankSession.status == "pending", BankSession.created_at < before).delete()


def sessions_to_watch(db: Session) -> list[BankSession]:
    """Sessions dont l'échéance peut donner lieu à une alerte (actives ou déjà expirées)."""
    return db.query(BankSession).filter(BankSession.status.in_(("active", "expired"))).order_by(BankSession.id).all()


def list_links(db: Session) -> list[BankLink]:
    return db.query(BankLink).order_by(BankLink.account_id).all()


def links_of_session(db: Session, session_id: int) -> list[BankLink]:
    return db.query(BankLink).filter(BankLink.session_id == session_id).all()


def link_by_account(db: Session, account_id: int) -> BankLink | None:
    return db.query(BankLink).filter(BankLink.account_id == account_id).first()


def link_by_uid(db: Session, account_uid: str) -> BankLink | None:
    return db.query(BankLink).filter(BankLink.account_uid == account_uid).first()


def due_links(db: Session, synced_before: datetime) -> list[BankLink]:
    """Liens d'une session active jamais tentés, ou dont la dernière tentative précède `synced_before`."""
    return (db.query(BankLink).join(BankSession, BankSession.id == BankLink.session_id)
            .filter(BankSession.status == "active",
                    (BankLink.last_sync_at.is_(None)) | (BankLink.last_sync_at < synced_before))
            .order_by(BankLink.account_id).all())


def external_refs(db: Session, account_id: int) -> set[str]:
    rows = (db.query(Transaction.external_ref)
            .filter(Transaction.account_id == account_id, Transaction.external_ref.isnot(None)).all())
    return {ref for (ref,) in rows if ref}
