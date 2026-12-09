"""Acheter ou louer : patrimoine net comparé année par année.

Fonctions pures. Les deux scénarios ont le même effort mensuel :
- « acheter » : apport + frais de notaire versés au départ, mensualité du prêt (`domain.loans.monthly_payment`),
  taxe foncière, charges et entretien (% du prix, qui suit la hausse du bien). Patrimoine = valeur du bien nette des
  frais de vente − capital restant dû ;
- « louer » : le capital qui serait sorti au départ (apport + frais de notaire) est placé, et chaque mois la
  différence « coût du propriétaire − loyer » est placée (ou retirée si le loyer est plus cher). Patrimoine = placement
  net d'impôt (taux forfaitaire sur la plus-value, nul en cas de moins-value).
Hausse du prix et rendement composés mensuellement à `(1 + taux)^(1/12) − 1` ; le loyer est revalorisé une fois par an.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from app.domain.loans import monthly_payment

Winner = Literal["buy", "rent", "tie"]
TIE_TOLERANCE = 0.01
DEBT_EPSILON = 0.005


@dataclass(frozen=True)
class BuyOrRentInputs:
    price: float
    down_payment: float
    notary_pct: float  # frais de notaire, % du prix
    loan_rate_pct: float
    loan_years: int
    property_tax_yearly: float
    charges_monthly: float  # charges de copropriété
    maintenance_pct: float  # entretien, % du prix par an
    price_growth_pct: float
    monthly_rent: float  # loyer du premier mois
    rent_growth_pct: float
    return_pct: float  # rendement brut annuel du capital resté placé
    tax_pct: float  # impôt sur la plus-value du placement
    selling_cost_pct: float  # frais de vente du bien, % de sa valeur
    horizon_years: int


@dataclass(frozen=True)
class YearPoint:
    year: int
    buy: float  # patrimoine net si j'achète
    rent: float  # patrimoine net si je loue


@dataclass(frozen=True)
class BuyOrRent:
    initial_capital: float  # apport + frais de notaire
    loan_amount: float
    monthly_payment: float
    owner_monthly_cost: float  # premier mois : mensualité + taxe foncière + charges + entretien
    final_buy: float
    final_rent: float
    difference: float  # acheter − louer
    advantage: float
    winner: Winner
    break_even_years: int | None  # première année à partir de laquelle acheter reste devant
    points: list[YearPoint]


def _validate(i: BuyOrRentInputs) -> None:
    if i.price <= 0 or i.horizon_years < 1 or not 0 <= i.down_payment <= i.price or i.loan_years < 1:
        raise ValueError("invalid buy-or-rent inputs")


def _net_of_tax(pot: float, contributed: float, tax_pct: float) -> float:
    return pot - max(pot - contributed, 0.0) * tax_pct / 100.0


def compare_buy_or_rent(i: BuyOrRentInputs) -> BuyOrRent:
    """Lève `ValueError` si prix, apport, durée du prêt ou horizon sont incohérents."""
    _validate(i)
    initial = round(i.down_payment + i.price * i.notary_pct / 100.0, 2)
    loan = round(i.price - i.down_payment, 2)
    loan_months = i.loan_years * 12
    payment = monthly_payment(loan, i.loan_rate_pct, loan_months) if loan > 0 else 0.0
    loan_monthly_rate = i.loan_rate_pct / 1200.0
    invest_rate = (1 + i.return_pct / 100.0) ** (1 / 12) - 1

    def buyer_wealth(month: int, debt: float) -> float:
        value: float = i.price * (1 + i.price_growth_pct / 100.0) ** (month / 12)
        return float(value * (1 - i.selling_cost_pct / 100.0) - debt)

    debt, pot, contributed = loan, initial, initial
    owner_first = 0.0
    points = [YearPoint(0, round(buyer_wealth(0, debt), 2), round(_net_of_tax(pot, contributed, i.tax_pct), 2))]
    for month in range(1, i.horizon_years * 12 + 1):
        due = payment if month <= loan_months else 0.0
        maintenance = i.maintenance_pct / 100.0 * i.price * (1 + i.price_growth_pct / 100.0) ** ((month - 1) / 12) / 12
        owner_cost = due + i.property_tax_yearly / 12 + i.charges_monthly + maintenance
        if month == 1:
            owner_first = owner_cost
        rent = i.monthly_rent * (1 + i.rent_growth_pct / 100.0) ** ((month - 1) // 12)
        flow = owner_cost - rent
        pot = pot * (1 + invest_rate) + flow
        contributed += flow
        debt = debt * (1 + loan_monthly_rate) - due
        if debt < DEBT_EPSILON:
            debt = 0.0
        if month % 12 == 0:
            points.append(YearPoint(
                month // 12, round(buyer_wealth(month, debt), 2), round(_net_of_tax(pot, contributed, i.tax_pct), 2),
            ))

    final = points[-1]
    difference = round(final.buy - final.rent, 2)
    behind = [p.year for p in points if p.buy < p.rent]
    last_behind = max(behind) if behind else None
    return BuyOrRent(
        initial_capital=initial, loan_amount=loan, monthly_payment=payment, owner_monthly_cost=round(owner_first, 2),
        final_buy=final.buy, final_rent=final.rent, difference=difference, advantage=abs(difference),
        winner="tie" if abs(difference) < TIE_TOLERANCE else ("buy" if difference > 0 else "rent"),
        break_even_years=0 if last_behind is None else (last_behind + 1 if last_behind < final.year else None),
        points=points,
    )
