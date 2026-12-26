"""Récurrences attendues sur un compte relié à une banque : questions, échéances non reçues, opérations reconnues."""
from datetime import date

from pydantic import BaseModel


class ExpectedOperation(BaseModel):
    """Opération de la banque face à l'échéance qu'elle réalise (peut-être)."""
    recurring_id: int
    recurring_name: str
    due_date: date
    expected_amount: float  # devise de la récurrence, comme `amount`
    currency: str
    transaction_id: int
    transaction_date: date
    label: str
    amount: float
    amount_changed: bool  # au-delà de la tolérance
    can_update_amount: bool  # faux pour un salaire (montant tenu par sa configuration)


class MissingRecurring(BaseModel):
    recurring_id: int
    recurring_name: str
    due_date: date
    expected_amount: float
    currency: str
    action_id: str  # identifiant au Centre d'Actions, pour écarter l'alerte


class ExpectedRecurringRead(BaseModel):
    tracked_recurring_ids: list[int]  # récurrences suivies par la banque : jamais générées
    questions: list[ExpectedOperation]
    missing: list[MissingRecurring]
    recognized: list[ExpectedOperation]  # 30 derniers jours


class ExpectedAnswer(BaseModel):
    transaction_id: int
    accepted: bool
    update_amount: bool = False  # « oui, et c'est le nouveau montant »
