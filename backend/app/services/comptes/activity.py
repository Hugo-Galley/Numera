"""Les deux dates d'un compte : dernière activité (rappel du bandeau) et solde vérifié (revue de mois).

Seul point d'écriture de `last_activity_at` et `last_verified_at` ; l'appelant valide la transaction."""
from datetime import datetime

from app.core.time import utcnow_naive
from app.models.account import Account


def record_activity(account: Account) -> None:
    """Une saisie ou un import : le compte est suivi, mais son solde n'est pas validé pour autant."""
    account.last_activity_at = utcnow_naive()


def mark_verified(account: Account, now: datetime | None = None) -> None:
    """Solde validé explicitement par l'utilisateur, ou égal à celui lu à la source (banque, crypto)."""
    account.last_verified_at = account.last_activity_at = now or utcnow_naive()
