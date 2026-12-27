"""Annulation des modifications d'un agent : ce qui a changé depuis, ou qu'une règle métier refuse, reste en place."""
from collections.abc import Callable
from datetime import datetime
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, DomainError, InvalidOperationError, NotFoundError
from app.core.i18n import tr
from app.core.time import utcnow_naive
from app.domain.agent_edits import LINK_FIELDS, TRANSACTIONS, Row, RowChange, Snapshot, created_groups, is_current, transfer_groups
from app.models.agent_edit import AgentEdit
from app.models.transaction import Transaction
from app.models.transaction_split import TransactionSplit
from app.repositories.budget import transactions as transaction_repo
from app.repositories.systeme import agent_edits as repo
from app.schemas.agent_edits import AgentEditUndoResult, SkippedRow
from app.services.budget import reimbursements as remb
from app.services.budget.balances import recalculate_running_balances
from app.services.budget.splits import check_split_compatible
from app.services.budget.transaction_writes import check_after_initial_balance
from app.services.budget.transfers import check_leg_type
from app.services.systeme.agent_edits.recorder import exclusive_session


def _check_splits(tx: Transaction, target: Row, parts: list[Row] | None) -> None:
    if parts is None:
        check_split_compatible(tx, target["type"], target["amount"], target["is_transfer"])
        return
    total = round(sum(p["amount"] for p in parts) * 100)
    if parts and (target["type"] != "Sortie" or target["is_transfer"] or total != round(target["amount"] * 100)):
        raise InvalidOperationError(tr("errors.split_adjust_before_amount"))


def _check_references(db: Session, before: Row) -> None:
    """Une catégorie, un marchand ou un tag supprimé depuis ne peut pas être remis sur la ligne."""
    parts = before.get("splits") or []
    wanted = {
        "categories": [before.get("category_id"), *(p["category_id"] for p in parts)],
        "merchants": [before.get("merchant_id")],
        "tags": before.get("tags") or [],
    }
    for entity, ids in wanted.items():
        if repo.missing_ids(db, entity, [i for i in ids if i is not None]):
            raise ConflictError(tr("agent_edits.skipped.missing"))


def _restore_transaction(db: Session, change: RowChange, current: Snapshot) -> None:
    before = dict(change.before or {})
    tx: Transaction = repo.row(db, TRANSACTIONS, change.row_id)
    target = current[TRANSACTIONS][change.row_id] | before
    _check_references(db, before)
    if "date" in before:
        check_after_initial_balance(db, tx.account_id, datetime.fromisoformat(before["date"]), tx.id)
    if not LINK_FIELDS.keys() & before.keys():
        check_leg_type(tx, target["type"])
    remb.check_transaction_change(db, tx, target["type"], target["amount"])
    parts = before.pop("splits", None)
    _check_splits(tx, target, parts)
    if parts is not None:
        tx.splits = [TransactionSplit(**p) for p in parts]
    if "tags" in before:
        tx.tags = transaction_repo.tags_by_ids(db, before.pop("tags"))
    for field, value in before.items():
        setattr(tx, field, datetime.fromisoformat(value) if field == "date" else value)
    tx.is_exceptional = tx.is_exceptional and tx.type == "Sortie"


def _restore(db: Session, change: RowChange, current: Snapshot) -> None:
    if change.entity == TRANSACTIONS:
        _restore_transaction(db, change, current)
        return
    row = repo.row(db, change.entity, change.row_id)
    for field, value in (change.before or {}).items():
        setattr(row, field, value)


def _remove(db: Session, change: RowChange, _current: Snapshot) -> None:
    if repo.is_referenced(db, change.entity, change.row_id):
        raise ConflictError(tr("agent_edits.skipped.used"))
    db.delete(repo.row(db, change.entity, change.row_id))


Step = Callable[[Session, RowChange, Snapshot], None]


def _try_group(db: Session, group: list[RowChange], current: Snapshot, step: Step) -> str | None:
    """Annule les lignes du groupe ensemble ; rend la raison si une seule l'empêche."""
    if not all(is_current(change, current) for change in group):
        return tr("agent_edits.skipped.changed")
    savepoint = db.begin_nested()
    try:
        for change in group:
            step(db, change, current)
            db.flush()
        savepoint.commit()
    except (DomainError, IntegrityError) as exc:
        savepoint.rollback()
        return exc.detail if isinstance(exc, DomainError) else tr("agent_edits.skipped.conflict")
    return None


def _undo_edit(db: Session, edit: AgentEdit) -> tuple[int, list[SkippedRow]]:
    changes = [RowChange(c.entity, c.row_id, c.before, c.after) for c in edit.changes]
    labels = {(c.entity, c.row_id): c.label for c in edit.changes}
    modified = transfer_groups([c for c in changes if c.before is not None])
    created = created_groups([c for c in changes if c.before is None])
    current = repo.snapshot(db)
    restored, skipped = 0, []
    steps: list[tuple[list[RowChange], Step]] = [*((g, _restore) for g in modified), *((g, _remove) for g in created)]
    for group, step in steps:
        reason = _try_group(db, group, current, step)
        if reason is None:
            restored += len(group)
        else:
            skipped += [SkippedRow(entity=c.entity, label=labels[c.key], reason=reason) for c in group]
    for account_id in _accounts(db, changes):
        recalculate_running_balances(db, account_id)
    if restored:
        edit.undone_at, edit.restored_rows, edit.skipped_rows = utcnow_naive(), restored, len(skipped)
    db.flush()
    return restored, skipped


def _accounts(db: Session, changes: list[RowChange]) -> set[int]:
    rows: list[Any] = transaction_repo.get_many(db, [c.row_id for c in changes if c.entity == TRANSACTIONS])
    return {row.account_id for row in rows}


def undo_edits(db: Session, ids: list[int]) -> AgentEditUndoResult:
    """Annule les actions choisies, de la plus récente à la plus ancienne, en une fois.

    Une action dont rien n'a pu être rétabli reste annulable."""
    restored, skipped = 0, []
    with exclusive_session(db) as session:
        edits = repo.newest_first(session, ids)
        if len(edits) != len(ids):
            raise NotFoundError(tr("agent_edits.edit_not_found"))
        if any(edit.undone_at for edit in edits):
            raise ConflictError(tr("agent_edits.already_undone"))
        for edit in edits:
            count, left = _undo_edit(session, edit)
            restored += count
            skipped += left
    return AgentEditUndoResult(restored=restored, skipped=skipped)
