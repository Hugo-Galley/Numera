"""Connexion bancaire Enable Banking : réglages, banques, consentement, sessions, liens de comptes et synchro."""
from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.controllers.deps import get_db, require_alpha_connections
from app.core.sync_bridge import run_async
from app.schemas.banking import (
    AspspRead,
    BankAuthorizeRequest,
    BankAuthorizeResponse,
    BankingSettingsRead,
    BankingSettingsUpdate,
    BankLinkRead,
    BankLinkUpdate,
    BankSessionCreate,
    BankSessionRead,
)
from app.services.comptes.banking import config, links, sessions, sync

router = APIRouter(prefix="/banking", tags=["banking"])


@router.get("/settings", response_model=BankingSettingsRead)
def get_settings(db: Session = Depends(get_db)) -> BankingSettingsRead:
    return config.get_settings(db)


@router.put("/settings", response_model=BankingSettingsRead, dependencies=[Depends(require_alpha_connections)])
def update_settings(payload: BankingSettingsUpdate, db: Session = Depends(get_db)) -> BankingSettingsRead:
    return run_async(config.update_settings(db, payload))


@router.get("/aspsps", response_model=list[AspspRead], dependencies=[Depends(require_alpha_connections)])
def list_aspsps(country: str = Query("FR", pattern=r"^[A-Z]{2}$"), db: Session = Depends(get_db)) -> list[AspspRead]:
    return run_async(sessions.list_aspsps(db, country))


@router.post("/authorize", response_model=BankAuthorizeResponse, dependencies=[Depends(require_alpha_connections)])
def authorize(payload: BankAuthorizeRequest, db: Session = Depends(get_db)) -> BankAuthorizeResponse:
    url = run_async(sessions.authorize(db, payload.aspsp_name, payload.country, payload.renew_session_id))
    return BankAuthorizeResponse(url=url)


@router.post("/sessions", response_model=BankSessionRead, dependencies=[Depends(require_alpha_connections)])
def complete_session(payload: BankSessionCreate, db: Session = Depends(get_db)) -> BankSessionRead:
    return run_async(sessions.complete_session(db, payload.code, payload.state))


@router.get("/sessions", response_model=list[BankSessionRead])
def list_sessions(db: Session = Depends(get_db)) -> list[BankSessionRead]:
    return sessions.list_sessions(db)


@router.delete("/sessions/{session_id}", status_code=204)
def delete_session(session_id: int, db: Session = Depends(get_db)) -> None:
    run_async(sessions.delete_session(db, session_id))


@router.get("/links", response_model=list[BankLinkRead])
def list_links(db: Session = Depends(get_db)) -> list[BankLinkRead]:
    return links.list_links(db)


@router.put("/links/{account_id}", response_model=BankLinkRead, dependencies=[Depends(require_alpha_connections)])
def link_account(account_id: int, payload: BankLinkUpdate, db: Session = Depends(get_db)) -> BankLinkRead:
    return links.link_account(db, account_id, payload.session_id, payload.account_uid)


@router.delete("/links/{account_id}", status_code=204)
def unlink_account(account_id: int, db: Session = Depends(get_db)) -> None:
    links.unlink_account(db, account_id)


@router.post("/links/{account_id}/sync", response_model=BankLinkRead, dependencies=[Depends(require_alpha_connections)])
def sync_now(account_id: int, request: Request, db: Session = Depends(get_db)) -> BankLinkRead:
    """Synchro lancée par l'utilisateur : son adresse et son navigateur sont transmis à la banque (hors quota)."""
    return run_async(sync.sync_link(db, account_id, psu=sync.psu_of(request)))
