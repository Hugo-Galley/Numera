from typing import TYPE_CHECKING

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.controllers.deps import get_db, require_alpha_connections
from app.core.sync_bridge import run_async
from app.schemas.connection import ConnectionRead, ConnectionsSettings, ConnectionUpsert
from app.services.comptes import alpha_connections
from app.services.comptes import crypto_sync as service

if TYPE_CHECKING:
    from app.models.account_connection import AccountConnection

router = APIRouter(prefix="/connections", tags=["connections"])


@router.get("", response_model=list[ConnectionRead])
def list_connections(db: Session = Depends(get_db)) -> "list[AccountConnection]":
    return service.list_connections(db)


@router.get("/settings", response_model=ConnectionsSettings)
def get_settings(db: Session = Depends(get_db)) -> ConnectionsSettings:
    return ConnectionsSettings(enabled=alpha_connections.is_enabled(db))


@router.put("/settings", response_model=ConnectionsSettings)
def update_settings(payload: ConnectionsSettings, db: Session = Depends(get_db)) -> ConnectionsSettings:
    return ConnectionsSettings(enabled=alpha_connections.set_enabled(db, payload.enabled))


@router.put("/{account_id}", response_model=ConnectionRead, dependencies=[Depends(require_alpha_connections)])
def connect(account_id: int, payload: ConnectionUpsert, db: Session = Depends(get_db)) -> "AccountConnection":
    run_async(service.ensure_read_only(payload.provider, payload.credentials))
    return service.connect(db, account_id, payload.provider, payload.credentials)


@router.delete("/{account_id}", status_code=204)
def disconnect(account_id: int, db: Session = Depends(get_db)) -> None:
    service.disconnect(db, account_id)


@router.post("/{account_id}/sync", response_model=ConnectionRead, dependencies=[Depends(require_alpha_connections)])
def sync_now(account_id: int, db: Session = Depends(get_db)) -> "AccountConnection":
    return run_async(service.sync_account(db, account_id))
