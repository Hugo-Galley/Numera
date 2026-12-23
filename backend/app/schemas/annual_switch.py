"""Passage d'un abonnement mensuel à l'annuel : simulation et bascule de la récurrence."""
from typing import Literal

from pydantic import BaseModel

from app.schemas.types import Amount, BoundedDatetime


class AnnualSwitchRequest(BaseModel):
    annual_amount: Amount  # prix annuel, dans la devise de la récurrence
    switch_date: BoundedDatetime  # date du premier paiement annuel


class AnnualSwitchSimulation(BaseModel):
    recurring_id: int
    name: str
    currency: str
    monthly_amount: float
    annual_amount: float
    remaining_amount: float
    billed_months: int  # mensualités prélevées dans l'année (12 moins les mois exclus)
    current_annual_cost: float  # ces mensualités, sur un an
    annual_monthly_equivalent: float  # prix annuel ramené au mois
    first_year_cost: float  # prix annuel + reste dû sur la formule mensuelle
    annual_saving: float  # par an, à partir de la deuxième année (négatif : perte)
    first_year_saving: float
    saving_pct: float
    free_months: float  # économie annuelle exprimée en mensualités
    verdict: Literal["worth_it", "worth_it_later", "neutral", "not_worth_it"]
