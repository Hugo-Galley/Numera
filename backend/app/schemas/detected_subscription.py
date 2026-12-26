"""Dépenses récurrentes repérées dans les opérations, à confirmer par l'utilisateur."""
from datetime import date
from typing import Literal

from pydantic import BaseModel


class DetectedSubscription(BaseModel):
    key: str  # identifiant stable de la série, à renvoyer avec la réponse
    account_id: int
    account_name: str
    name: str
    amount: float  # dernier paiement, dans `currency`
    currency: str
    amount_varies: bool  # les deux derniers paiements diffèrent
    frequency: Literal["monthly", "quarterly", "yearly"]
    occurrences: int
    last_date: date
    category_name: str | None = None


class DetectedAnswer(BaseModel):
    account_id: int
    key: str
    # subscription : c'est un abonnement ; recurring : récurrent, mais autre chose (loyer, crédit) ; no : plus jamais demandé
    answer: Literal["subscription", "recurring", "no"]


class DetectedAnswerRead(BaseModel):
    recurring_id: int | None  # récurrence créée ; vide après un « non »
