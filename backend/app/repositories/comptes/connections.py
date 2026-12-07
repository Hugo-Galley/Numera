from datetime import datetime

from sqlalchemy.orm import Session

from app.models.account_connection import AccountConnection
from app.models.balance_snapshot import BalanceSnapshot


def list_all(db: Session) -> list[AccountConnection]:
    return db.query(AccountConnection).order_by(AccountConnection.account_id).all()


def get(db: Session, account_id: int) -> AccountConnection | None:
    return db.query(AccountConnection).filter(AccountConnection.account_id == account_id).first()


def due(db: Session, synced_before: datetime) -> list[AccountConnection]:
    return (db.query(AccountConnection)
            .filter((AccountConnection.last_sync_at.is_(None)) | (AccountConnection.last_sync_at < synced_before))
            .order_by(AccountConnection.account_id).all())


def synced_snapshot_since(db: Session, account_id: int, since: datetime, note: str) -> BalanceSnapshot | None:
    """Relevé écrit par la synchro depuis `since` (un relevé saisi à la main n'est jamais réécrit)."""
    return (db.query(BalanceSnapshot)
            .filter(BalanceSnapshot.account_id == account_id, BalanceSnapshot.note == note,
                    BalanceSnapshot.date >= since, BalanceSnapshot.is_zero_point.is_(False))
            .order_by(BalanceSnapshot.date.desc()).first())
