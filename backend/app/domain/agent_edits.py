"""Journal des modifications d'un agent : différence entre deux photos de la base et groupes à annuler ensemble."""
from dataclasses import dataclass
from typing import Any

Row = dict[str, Any]
Snapshot = dict[str, dict[int, Row]]  # table -> id -> valeurs

TRANSACTIONS = "transactions"
INVESTMENTS = "investment_transactions"
LINK_FIELDS = {"linked_transaction_id": TRANSACTIONS, "linked_investment_transaction_id": INVESTMENTS}


@dataclass(frozen=True)
class RowChange:
    entity: str
    row_id: int
    before: Row | None  # None : ligne créée
    after: Row

    @property
    def key(self) -> tuple[str, int]:
        return self.entity, self.row_id


def diff(before: Snapshot, after: Snapshot) -> list[RowChange]:
    """Lignes créées (toutes leurs valeurs) et modifiées (champs changés). Une ligne disparue est une erreur : aucune
    action d'agent ne supprime, et le journal ne saurait pas la rétablir."""
    changes = []
    for entity, rows in after.items():
        known = before.get(entity, {})
        if known.keys() - rows.keys():
            raise ValueError(f"rows removed from {entity}")
        for row_id, row in rows.items():
            old = known.get(row_id)
            if old is None:
                changes.append(RowChange(entity, row_id, None, row))
            elif old != row:
                fields = [f for f in row if row[f] != old[f]]
                changes.append(RowChange(entity, row_id, {f: old[f] for f in fields}, {f: row[f] for f in fields}))
    return changes


def is_current(change: RowChange, current: Snapshot) -> bool:
    """La ligne porte encore, sur les champs journalisés, les valeurs laissées par l'agent."""
    row = current.get(change.entity, {}).get(change.row_id)
    return row is not None and all(row.get(f) == value for f, value in change.after.items())


def _partners(change: RowChange) -> set[tuple[str, int]]:
    values = [v for v in (change.before, change.after) if v]
    return {(entity, v[f]) for f, entity in LINK_FIELDS.items() for v in values if v.get(f) is not None}


def transfer_groups(changes: list[RowChange]) -> list[list[RowChange]]:
    """Lignes modifiées, regroupées par virement : ses deux côtés s'annulent ensemble ou pas du tout."""
    groups: list[tuple[set[tuple[str, int]], list[RowChange]]] = []
    for change in changes:
        keys, members = {change.key} | _partners(change), [change]
        separate = []
        for group in groups:
            if group[0] & keys:
                keys |= group[0]
                members = group[1] + members
            else:
                separate.append(group)
        groups = [*separate, (keys, members)]
    return [members for _, members in groups]


def created_groups(changes: list[RowChange]) -> list[list[RowChange]]:
    """Lignes créées dans l'ordre où les supprimer. `merchant_aliases` : table disparue, encore citée par un vieux journal
    (ses lignes sont alors signalées comme changées, et le marchand créé avec elles reste avec elles)."""
    aliases = [c for c in changes if c.entity == "merchant_aliases"]
    merchants = {c.row_id for c in changes if c.entity == "merchants"}
    groups = [[c] for c in changes if c.entity == "categorization_rules"]
    groups += [[c] for c in aliases if c.after["merchant_id"] not in merchants]
    groups += [
        [*(a for a in aliases if a.after["merchant_id"] == c.row_id), c] for c in changes if c.entity == "merchants"]
    return groups + [[c] for c in changes if c.entity in ("tags", "categories")]
