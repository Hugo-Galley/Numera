"""Lecture et purge du journal des modifications d'un agent (interface seulement)."""
from datetime import timedelta

from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.core.i18n import tr
from app.core.time import utcnow_naive
from app.models.agent_edit import AgentEdit
from app.repositories.systeme import agent_edits as repo
from app.schemas.agent_edits import AgentEditDetail, AgentEditPage, AgentEditRead
from app.services.systeme.agent_edits.describe import describe_changes, summary

RETENTION = timedelta(days=365)


def _read(edit: AgentEdit) -> AgentEditRead:
    return AgentEditRead(
        id=edit.id, created_at=edit.created_at, token_name=edit.token_name, summary=summary(edit),
        touched_transactions=edit.touched_transactions, undone_at=edit.undone_at, restored_rows=edit.restored_rows,
        skipped_rows=edit.skipped_rows)


def list_edits(db: Session, limit: int, offset: int) -> AgentEditPage:
    items, total = repo.page(db, limit, offset)
    return AgentEditPage(items=[_read(edit) for edit in items], total=total)


def get_edit(db: Session, edit_id: int) -> AgentEditDetail:
    edit = repo.get(db, edit_id)
    if edit is None:
        raise NotFoundError(tr("agent_edits.edit_not_found"))
    return AgentEditDetail(**_read(edit).model_dump(), changes=describe_changes(db, edit.changes))


def purge_old_edits(db: Session) -> None:
    """Le journal est gardé 12 mois (tâche de fond)."""
    repo.delete_before(db, utcnow_naive() - RETENTION)
    db.commit()
