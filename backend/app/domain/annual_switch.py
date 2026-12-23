"""Passage d'un abonnement mensuel à un paiement annuel (calcul pur)."""
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, Literal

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


def simulate_annual_switch(monthly_amount: float, annual_amount: float, remaining_amount: float = 0.0,
                           billed_months: int = 12) -> AnnualSwitch:
    """Mensualités d'une année (`billed_months`, hors mois exclus) comparées au prix annuel, dans la devise de l'abonnement.

    `remaining_amount` : ce qui reste dû sur la formule mensuelle au moment du passage (fin d'engagement,
    mois entamé) ; il ne pèse que sur la première année. Verdict : « worth_it » si la première année
    rapporte déjà, « worth_it_later » si l'économie ne vient qu'à partir de la deuxième année.
    """
    current = round(monthly_amount * billed_months, 2)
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


def annual_successor(monthly: Any, rules: Sequence[Any]) -> Any | None:
    """Récurrence annuelle qui prend la suite de `monthly` après un passage prévu à l'avance.

    Même compte, même nom, et un premier paiement le lendemain de la fin de la formule mensuelle."""
    if monthly.frequency != "monthly" or monthly.end_date is None:
        return None
    first_payment = monthly.end_date.date() + timedelta(days=1)
    return next((r for r in rules if r.frequency == "yearly" and r.frequency_changed_at is not None
                 and r.frequency_changed_at.date() == first_payment
                 and (r.account_id, r.name, r.type) == (monthly.account_id, monthly.name, monthly.type)), None)


def planned_annual_ids(rules: Sequence[Any], today: date) -> set[int]:
    """Récurrences annuelles pas encore commencées : la formule mensuelle qu'elles remplacent compte toujours."""
    successors = [annual_successor(rule, rules) for rule in rules]
    return {s.id for s in successors if s is not None and s.start_date.date() > today}
