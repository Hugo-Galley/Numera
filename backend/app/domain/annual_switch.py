"""Passage d'un abonnement mensuel à un paiement annuel (calcul pur)."""
from dataclasses import dataclass
from typing import Literal

Verdict = Literal["worth_it", "worth_it_later", "neutral", "not_worth_it"]


@dataclass(frozen=True)
class AnnualSwitch:
    current_annual_cost: float
    annual_monthly_equivalent: float
    first_year_cost: float
    annual_saving: float
    first_year_saving: float
    saving_pct: float
    free_months: float
    verdict: Verdict


def _verdict(annual_saving: float, first_year_saving: float) -> Verdict:
    if annual_saving > 0:
        return "worth_it" if first_year_saving > 0 else "worth_it_later"
    return "neutral" if annual_saving == 0 else "not_worth_it"


def simulate_annual_switch(monthly_amount: float, annual_amount: float, remaining_amount: float = 0.0) -> AnnualSwitch:
    """Douze mensualités comparées au prix annuel, dans la devise de l'abonnement.

    `remaining_amount` : ce qui reste dû sur la formule mensuelle au moment du passage (fin d'engagement,
    mois entamé) ; il ne pèse que sur la première année. Verdict : « worth_it » si la première année
    rapporte déjà, « worth_it_later » si l'économie ne vient qu'à partir de la deuxième année.
    """
    current = round(monthly_amount * 12, 2)
    annual_saving = round(current - annual_amount, 2)
    first_year_saving = round(annual_saving - remaining_amount, 2)
    return AnnualSwitch(
        current_annual_cost=current,
        annual_monthly_equivalent=round(annual_amount / 12, 2),
        first_year_cost=round(annual_amount + remaining_amount, 2),
        annual_saving=annual_saving,
        first_year_saving=first_year_saving,
        saving_pct=round(annual_saving / current * 100, 1) if current else 0.0,
        free_months=round(annual_saving / monthly_amount, 1) if monthly_amount else 0.0,
        verdict=_verdict(annual_saving, first_year_saving),
    )
