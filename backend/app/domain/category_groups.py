"""Nom et ordre des groupes de catégories (calcul pur)."""
from typing import Any


def group_key(name: str) -> str:
    """Deux noms de même clé désignent le même groupe : casse et espaces autour ignorés, accents distingués.

    À calculer en Python : le `lower()` de SQLite ignore les lettres accentuées."""
    return name.strip().casefold()


def display_order(groups: list[Any]) -> list[Any]:
    """Ordre de la liste : position choisie, puis nom."""
    return sorted(groups, key=lambda g: (g.position, group_key(g.name)))


def moved(groups: list[Any], group: Any, position: int) -> list[Any]:
    """Groupes dans leur nouvel ordre, `group` placé au rang `position` (à partir de 1, plafonné au dernier)."""
    others = [g for g in display_order(groups) if g is not group]
    return [*others[:position - 1], group, *others[position - 1:]]
