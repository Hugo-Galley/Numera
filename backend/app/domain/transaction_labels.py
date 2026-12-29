"""Libellés bruts d'une transaction importée et note personnelle.

L'import (CSV ou banque) recopie souvent le libellé du relevé dans `note` : cette copie n'est pas une note de
l'utilisateur. Rien n'est effacé en base (règles, recherche et doublons s'en servent) ; ce module dit seulement ce qui
relève du relevé et ce qui a été écrit à la main."""
from typing import Any

LABEL_MAX = 120  # taille de `transactions.original_merchant` : au-delà, le libellé y est coupé, pas dans `note`
# Notes posées par défaut par l'import CSV et la synchro bancaire quand le relevé n'en donne pas
DEFAULT_NOTES = frozenset({"imported csv", "enable banking"})


def _key(text: str) -> str:
    return " ".join(text.split()).casefold()


def _is_copy(note: str, label: str) -> bool:
    """Même texte (espaces et casse ignorés), ou texte complet d'un libellé coupé à `LABEL_MAX`."""
    return _key(note) == _key(label) or (len(label) >= LABEL_MAX and _key(note).startswith(_key(label)))


def _raw_labels(original_merchant: str | None, bank_merge: dict[str, Any] | None) -> list[str]:
    side = bank_merge or {}
    found = (original_merchant, side.get("merchant"), side.get("note"), side.get("previous_original_merchant"))
    return [label for label in found if label and _key(label) not in DEFAULT_NOTES]


def own_note(note: str | None, original_merchant: str | None, bank_merge: dict[str, Any] | None) -> str | None:
    """Note écrite par l'utilisateur ; None si elle est vide, posée par défaut ou recopiée du relevé."""
    if not note or not note.strip() or _key(note) in DEFAULT_NOTES:
        return None
    return None if any(_is_copy(note, label) for label in _raw_labels(original_merchant, bank_merge)) else note


def bank_labels(original_merchant: str | None, bank_merge: dict[str, Any] | None, note: str | None) -> list[str]:
    """Libellés distincts du relevé, chacun une fois et en entier ; vide pour une saisie à la main."""
    labels = _raw_labels(original_merchant, bank_merge)
    if note and any(_is_copy(note, label) for label in labels):
        labels.append(note)
    kept: list[str] = []
    for label in labels:
        if any(_is_copy(other, label) for other in kept):
            continue
        cut = next((i for i, other in enumerate(kept) if _is_copy(label, other)), None)
        if cut is None:
            kept.append(label)
        else:
            kept[cut] = label
    return kept
