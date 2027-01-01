"""Journal d'un agent en clair : résumé traduit et noms à la place des identifiants."""
from collections.abc import Callable
from typing import Any

from sqlalchemy.orm import Session

from app.core.i18n import format_number, tr, trn
from app.models.agent_edit import AgentEdit, AgentEditChange
from app.repositories.systeme import agent_edits as repo
from app.schemas.agent_edits import FieldChange, RowChangeRead

# Champs techniques, conséquences d'un champ affiché (mois de la date, montant dans la devise saisie, origine d'un lien…)
_HIDDEN = {
    "month_label", "original_amount", "original_type", "link_origin", "transfer_rule_id", "linked_transaction_id", "linked_investment_transaction_id",
    "is_transfer_ignored",
}


def summary(edit: AgentEdit) -> str:
    """Résumé dans la langue du lecteur : l'action, puis le nombre de transactions touchées quand il en dit plus."""
    text = tr(f"agent_edits.action.{edit.action}", subject=edit.subject or "")
    if edit.action == "transaction_updated" and edit.touched_transactions <= 1:
        return text
    if not edit.touched_transactions:
        return text
    return f"{text} ({trn('agent_edits.transactions', edit.touched_transactions)})"


class _Names:
    """Noms par table, chargés à la première demande."""

    def __init__(self, db: Session):
        self._db = db
        self._cache: dict[str, dict[int, str]] = {}

    def of(self, entity: str, row_id: int | None) -> str | None:
        if row_id is None:
            return None
        if entity not in self._cache:
            self._cache[entity] = repo.names(self._db, entity)
        return self._cache[entity].get(row_id, f"#{row_id}")


def _readers(names: _Names) -> dict[str, Callable[[Any], Any]]:
    return {
        "category_id": lambda v: names.of("categories", v),
        "group_id": lambda v: names.of("category_groups", v),
        "merchant_id": lambda v: names.of("merchants", v),
        "patterns": ", ".join,
        "tags": lambda v: ", ".join(str(names.of("tags", i)) for i in v) or None,
        "splits": lambda v: ", ".join(f"{names.of('categories', p['category_id']) or '-'} : {format_number(p['amount'])}" for p in v) or None,
    }


def _fields(change: AgentEditChange, readers: dict[str, Callable[[Any], Any]]) -> list[FieldChange]:
    before = change.before or {}
    fields = []
    for field, value in change.after.items():
        if field in _HIDDEN or (change.before is None and value in (None, False, [])):
            continue
        read = readers.get(field, lambda v: v)
        fields.append(FieldChange(field=field, before=None if change.before is None else read(before[field]), after=read(value)))
    return fields


def describe_changes(db: Session, changes: list[AgentEditChange]) -> list[RowChangeRead]:
    readers = _readers(_Names(db))
    return [
        RowChangeRead(entity=c.entity, row_id=c.row_id, label=c.label, date=c.row_date, currency=c.currency, created=c.before is None,
                      fields=_fields(c, readers))
        for c in changes
    ]
