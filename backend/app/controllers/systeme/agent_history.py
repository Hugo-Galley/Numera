"""Journal des modifications faites par un agent : lecture et annulation, depuis l'interface seulement."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.controllers.deps import get_db, require_interactive_session
from app.schemas.agent_edits import AgentEditDetail, AgentEditPage, AgentEditUndo, AgentEditUndoResult
from app.services.systeme.agent_edits import history, undo

router = APIRouter(prefix="/admin/agent-edits", tags=["admin"], dependencies=[Depends(require_interactive_session)])


@router.get("", response_model=AgentEditPage)
def list_agent_edits(limit: int = Query(default=20, ge=1, le=100), offset: int = Query(default=0, ge=0), db: Session = Depends(get_db)) -> AgentEditPage:
    """Journal, de la modification la plus récente à la plus ancienne."""
    return history.list_edits(db, limit, offset)


@router.post("/undo", response_model=AgentEditUndoResult)
def undo_agent_edits(payload: AgentEditUndo, db: Session = Depends(get_db)) -> AgentEditUndoResult:
    return undo.undo_edits(db, payload.ids)


@router.get("/{edit_id}", response_model=AgentEditDetail)
def get_agent_edit(edit_id: int, db: Session = Depends(get_db)) -> AgentEditDetail:
    return history.get_edit(db, edit_id)
