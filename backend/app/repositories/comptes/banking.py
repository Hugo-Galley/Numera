from collections.abc import Iterable
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.bank_connection import BankLink, BankSession, DeletedBankOperation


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


def linked_since(db: Session) -> dict[int, datetime]:
    """Comptes reliés à une banque et date de leur liaison (même si l'accès a expiré : il sera renouvelé)."""
    return {link.account_id: link.created_at for link in db.query(BankLink.account_id, BankLink.created_at)}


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


def deleted_refs(db: Session, account_id: int) -> set[str]:
    """Références des opérations bancaires que l'utilisateur a supprimées de ce compte."""
    return set(db.scalars(select(DeletedBankOperation.external_ref)
                          .where(DeletedBankOperation.account_id == account_id)))


def remember_deleted(db: Session, account_id: int, external_refs: set[str]) -> None:
    known = deleted_refs(db, account_id)
    db.add_all(DeletedBankOperation(account_id=account_id, external_ref=ref) for ref in sorted(external_refs - known))
