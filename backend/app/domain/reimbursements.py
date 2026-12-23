"""Créances ouvertes : reste dû par devise et par débiteur. Fonction pure, aucune conversion ni somme entre devises."""
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any


@dataclass
class _Dues:
    debtor: str = ""
    claims: int = 0
    by_currency: dict[str, float] = field(default_factory=dict)

    def add(self, currency: str, remaining: float) -> None:
        self.claims += 1
        self.by_currency[currency] = self.by_currency.get(currency, 0.0) + remaining

    def amounts(self, order: list[str]) -> list[dict[str, Any]]:
        return [{"currency": c, "amount": round(self.by_currency[c], 2)} for c in order if c in self.by_currency]


def summarize_dues(claims: Iterable[tuple[str, str, float]]) -> dict[str, Any]:
    """Résumé de créances ouvertes `(débiteur, devise, reste dû)`.

    Les devises sont rangées de la plus fréquente à la moins fréquente ; les débiteurs, par reste dû décroissant dans
    la première (deux devises ne se comparent pas), puis par nom. Un débiteur est reconnu sans tenir compte de la casse."""
    frequency: Counter[str] = Counter()
    total = _Dues()
    debtors: dict[str, _Dues] = {}
    for debtor, currency, remaining in claims:
        frequency[currency] += 1
        total.add(currency, remaining)
        debtors.setdefault(debtor.strip().lower(), _Dues(debtor.strip())).add(currency, remaining)
    order = sorted(frequency, key=lambda c: (-frequency[c], c))
    ranked = sorted(debtors.values(), key=lambda d: ([-d.by_currency.get(c, 0.0) for c in order], d.debtor))
    return {
        "total_due": total.amounts(order),
        "debtors": [{"debtor": d.debtor, "claims": d.claims, "due": d.amounts(order)} for d in ranked],
    }
