"""Correspondance entre une règle de catégorisation et une opération : calcul pur, source unique.

Utilisée par l'import CSV, la synchro bancaire et l'application à tout l'historique.
"""
from collections.abc import Sequence
from typing import Any, Literal

RuleDirection = Literal["Entree", "Sortie"]

# Les intérêts sont de l'argent reçu ; un « Solde Initial » n'a pas de sens, seule une règle sans sens l'atteint
_DIRECTIONS: dict[str, RuleDirection] = {"Entree": "Entree", "Interets": "Entree", "Sortie": "Sortie"}


def direction_of(tx_type: str) -> RuleDirection | None:
    return _DIRECTIONS.get(tx_type)


def first_matching_rule(rules: Sequence[Any], merchant: str | None, note: str | None, tx_type: str) -> Any | None:
    """Première règle (dans l'ordre reçu) dont le motif figure dans le marchand ou la note et dont le sens convient."""
    merchant, note, direction = (merchant or "").lower(), (note or "").lower(), direction_of(tx_type)
    for rule in rules:
        if rule.direction and rule.direction != direction:
            continue
        pattern = rule.pattern.strip().lower()
        if pattern and (pattern in merchant or pattern in note):
            return rule
    return None


def rule_for_transaction(rules: Sequence[Any], tx: Any) -> Any | None:
    """Règle d'une transaction déjà enregistrée. Si une règle a changé son type, c'est le sens d'origine qui compte
    (sinon elle passerait à une autre règle au passage suivant) ; un type corrigé à la main l'emporte sur l'origine."""
    if tx.original_type and tx.original_type != tx.type:
        rule = first_matching_rule(rules, tx.merchant, tx.note, tx.original_type)
        if rule is not None and rule.transaction_type == tx.type:
            return rule
    return first_matching_rule(rules, tx.merchant, tx.note, tx.type)
