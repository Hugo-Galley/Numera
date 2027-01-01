"""Exécute une action d'agent et son inscription au journal en un seul bloc.

Les services appelés font leurs propres `commit` : dans la transaction englobante, ce ne sont que des points de
sauvegarde. Rien n'est écrit si l'action, le plafond ou le journal échoue, et aucun autre écrivain ne s'intercale."""
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime

from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleError
from app.core.i18n import tr
from app.domain.agent_edits import INVESTMENTS, TRANSACTIONS, RowChange, diff
from app.models.agent_edit import AgentEdit, AgentEditChange
from app.repositories.systeme import agent_edits as repo
from app.schemas.agent_edits import AgentEditResult, AgentIdentity
from app.services.investissement.portfolio.cache import invalidate as invalidate_portfolio_cache
from app.services.systeme.agent_edits.describe import describe_changes, summary

MAX_TRANSACTIONS = 200  # effets indirects compris (libellé de marchand, règles, virement relié)
CHANGES_IN_RESPONSE = 50


@contextmanager
def exclusive_session(db: Session, *, keep: bool = True) -> Iterator[Session]:
    """Session dont toutes les écritures sont validées ensemble à la sortie (`keep=False` : toutes défaites)."""
    db.rollback()  # la session de la requête ne garde ni verrou ni lecture ouverte
    with db.get_bind().engine.connect() as connection:
        repo.begin_exclusive(connection)
        session = Session(bind=connection, join_transaction_mode="create_savepoint", autoflush=False)
        try:
            yield session
            session.commit()
            if keep:
                connection.commit()
            else:
                connection.rollback()
        except BaseException:
            connection.rollback()
            raise
        finally:
            session.close()
            repo.release_driver(connection)
            invalidate_portfolio_cache()  # après la vraie validation, que les événements de session ne voient pas
    db.expire_all()


def _legs(db: Session, changes: list[RowChange]) -> dict[tuple[str, int], tuple[str | None, datetime, str]]:
    found = {}
    for entity in (TRANSACTIONS, INVESTMENTS):
        ids = [c.row_id for c in changes if c.entity == entity]
        found.update({(entity, row_id): context for row_id, context in repo.leg_context(db, entity, ids).items()})
    return found


def _entries(db: Session, changes: list[RowChange]) -> list[AgentEditChange]:
    legs = _legs(db, changes)
    entries = []
    for change in changes:
        entry = AgentEditChange(entity=change.entity, row_id=change.row_id, before=change.before, after=change.after)
        if change.key in legs:
            entry.label, entry.row_date, entry.currency = legs[change.key]
        else:
            current = repo.row(db, change.entity, change.row_id)
            texts = getattr(current, "patterns", None)  # règle de classement : pas de nom
            entry.label = texts[0] if texts else getattr(current, "name", None)
        entries.append(entry)
    return entries


def record(
    db: Session, agent: AgentIdentity, action: str, subject: str | None, operation: Callable[[Session], object], *, dry_run: bool,
) -> AgentEditResult:
    """Lance `operation`, journalise tout ce qu'elle a changé (même indirectement) et rend l'avant/après."""
    with exclusive_session(db, keep=not dry_run) as session:
        before = repo.snapshot(session)
        operation(session)
        session.flush()
        changes = diff(before, repo.snapshot(session))
        touched = sum(c.entity == TRANSACTIONS for c in changes)
        if touched > MAX_TRANSACTIONS:
            raise BusinessRuleError(tr("agent_edits.too_many", count=touched, limit=MAX_TRANSACTIONS))
        edit = AgentEdit(token_id=agent.token_id, token_name=agent.name, action=action, subject=subject and subject[:255],
                         touched_transactions=touched, changes=_entries(session, changes))
        if changes:
            repo.add_edit(session, edit)
        return AgentEditResult(
            id=None if dry_run else edit.id, dry_run=dry_run, summary=summary(edit), touched_transactions=touched,
            touched_rows=len(changes), changes=describe_changes(session, edit.changes[:CHANGES_IN_RESPONSE]))
