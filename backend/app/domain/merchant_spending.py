"""Dépenses par marchand : recherche tolérante, paiements d'abonnement, résumé (calcul pur). Tableau : `spending_table`."""
import re
import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any


@dataclass(frozen=True, slots=True)
class Purchase:
    merchant: str  # marchand canonique, sinon libellé
    labels: tuple[str, ...]  # tout ce qui permet de le retrouver : nom canonique et libellés bancaires
    day: str  # ISO
    amount: float  # net des remboursements, dans la devise de la vue
    subscription: bool


def _compact(text: str) -> str:
    """« McDonald's », « mc donalds » et « MCDONALDS » se valent : minuscules, sans accent, espace ni ponctuation."""
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]", "", plain)


def matches(purchase: Purchase, query: str) -> bool:
    needle = _compact(query)
    return any(needle in _compact(label) for label in purchase.labels)


def search_purchases(purchases: list[Purchase], query: str) -> list[Purchase]:
    """Tous les achats des marchands trouvés : un seul libellé reconnu suffit à retenir le marchand entier."""
    variants = {(p.merchant, p.labels): p for p in purchases}
    found = {p.merchant for p in variants.values() if matches(p, query)}
    return [p for p in purchases if p.merchant in found]


def is_subscription(recurring_id: int | None, category_role: str | None, kinds: Mapping[int, str]) -> bool:
    """Paiement d'une récurrence classée abonnement (charges fixes comprises), sinon catégorie de rôle abonnement.

    `kinds` : type effectif de chaque récurrence (`domain/subscriptions.py::resolve_kind`), qui l'emporte sur la catégorie."""
    if recurring_id is not None and recurring_id in kinds:
        return kinds[recurring_id] == "subscriptions"
    return category_role == "abonnement"


def purchase_summary(purchases: Iterable[Purchase]) -> dict[str, Any]:
    rows = list(purchases)
    days = [p.day for p in rows]
    return {
        "merchants": len({p.merchant for p in rows}),
        "purchases": len(rows),
        "average_purchase": round(sum(p.amount for p in rows) / len(rows), 2) if rows else None,
        "first_purchase": date.fromisoformat(min(days)) if rows else None,
        "last_purchase": date.fromisoformat(max(days)) if rows else None,
    }
