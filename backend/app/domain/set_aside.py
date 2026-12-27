"""Argent sorti du compte courant sans être dépensé : livrets, placements, autres comptes (calcul pur)."""
from dataclasses import dataclass, field

# Compte de destination d'un virement -> poste ; tout autre compte (courant, tiers, sans contrepartie liée) : `other_accounts`
_BUCKETS = {"epargne": "savings", "assurance_vie": "invested", "investissement": "invested"}


@dataclass
class SetAside:
    """Montants nets du mois : négatif, l'argent est revenu vers le compte courant."""

    savings: float = 0.0
    invested: float = 0.0
    other_accounts: float = 0.0
    savings_by_name: dict[str, float] = field(default_factory=dict)
    invested_by_name: dict[str, float] = field(default_factory=dict)

    def add_transfer(self, account_type: str | None, name: str | None, amount: float) -> None:
        """Virement vers ce compte (`amount` négatif : il en revient). `account_type` None : pas un compte à soi connu."""
        bucket = _BUCKETS.get(account_type or "")
        if bucket is None:
            self.other_accounts += amount
            return
        setattr(self, bucket, getattr(self, bucket) + amount)
        by_name: dict[str, float] = getattr(self, f"{bucket}_by_name")
        by_name[name or ""] = by_name.get(name or "", 0.0) + amount
