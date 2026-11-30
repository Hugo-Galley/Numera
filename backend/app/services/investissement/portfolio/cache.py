"""Cache bref de la valorisation d'un compte titres.

Plusieurs routes (budget, patrimoine, FIRE, Centre d'Actions, fiscalité) recalculent la même valorisation
(~170 ms par compte). Une entrée vit `TTL_SECONDS` au plus et est vidée dès qu'une session écrit en base
(flush ou commit, quelle que soit la requête ou la tâche de fond) : une lecture ne voit jamais un état antérieur
à une écriture visible. Un calcul démarré avant une écriture n'est pas mémorisé (génération).
"""
import copy
import time
from typing import Any

from sqlalchemy import event
from sqlalchemy.orm import Session

from app.core.i18n import get_language

TTL_SECONDS = 20.0

_entries: dict[tuple[Any, ...], tuple[float, dict[str, Any]]] = {}
_generation = 0


def invalidate(*_args: object) -> None:
    global _generation  # noqa: PLW0603 - compteur de génération du module, lu par les entrées du cache
    _generation += 1
    _entries.clear()


def generation() -> int:
    return _generation


def key(db: Session, account_id: int, fetch: bool, history: bool) -> tuple[Any, ...]:
    # La langue en fait partie : les avertissements de la valorisation sont rédigés avec tr()
    return (id(db.get_bind()), account_id, fetch, history, get_language())


def get(entry_key: tuple[Any, ...]) -> dict[str, Any] | None:
    entry = _entries.get(entry_key)
    if entry is None or time.monotonic() - entry[0] > TTL_SECONDS:
        return None
    return copy.deepcopy(entry[1])


def put(entry_key: tuple[Any, ...], value: dict[str, Any], started_at: int) -> None:
    if started_at == _generation:
        _entries[entry_key] = (time.monotonic(), copy.deepcopy(value))


event.listen(Session, "after_flush", invalidate)
event.listen(Session, "after_commit", invalidate)
