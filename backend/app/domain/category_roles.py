"""Rôle d'une catégorie : ce qui la distingue dans les calculs, quel que soit son nom.

`suggested_role` est le **seul** endroit où un nom de catégorie est comparé à un texte
(garde-fou `tests/garde_fous/test_category_name_guard.py`). Il ne sert qu'à la création : ensuite, seul
l'utilisateur change le rôle, et renommer une catégorie ne le modifie jamais.
"""
from typing import Literal, get_args

CategoryRole = Literal["investissement", "epargne", "abonnement", "salaire", "interets", "remboursement"]
ROLES: tuple[CategoryRole, ...] = get_args(CategoryRole)

# Argent mis de côté : jamais une dépense réelle
SAVINGS_ROLES: tuple[CategoryRole, ...] = ("investissement", "epargne")

_EXACT_NAMES: dict[str, CategoryRole] = {
    "Investissement": "investissement",
    "Epargne": "epargne",
    "Épargne": "epargne",
    "Abonnement": "abonnement",
    "Interets": "interets",
    "Intérêts": "interets",
    "Intérêt": "interets",
    "Interet": "interets",
    "Dividendes": "interets",
    "Dividende": "interets",
}


def suggested_role(name: str) -> CategoryRole | None:
    """Rôle proposé pour une catégorie créée sous ce nom, None si le nom ne dit rien."""
    lowered = name.lower()
    if lowered == "salaire":
        return "salaire"
    if lowered.startswith("remboursement"):
        return "remboursement"
    return _EXACT_NAMES.get(name)
