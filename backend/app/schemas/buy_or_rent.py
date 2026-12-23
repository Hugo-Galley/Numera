from typing import Literal

from pydantic import BaseModel, Field


class BuyOrRentQuery(BaseModel):
    """Hypothèses saisies (défauts raisonnables pour tout sauf prix, apport et loyer)."""

    price: float = Field(gt=0, lt=1e9, allow_inf_nan=False)
    down_payment: float = Field(ge=0, lt=1e9, allow_inf_nan=False)
    notary_pct: float = Field(default=7.5, ge=0, le=20, allow_inf_nan=False)
    loan_rate_pct: float = Field(default=3.5, ge=0, le=30, allow_inf_nan=False)
    loan_years: int = Field(default=20, ge=1, le=50)
    property_tax_yearly: float = Field(default=1000.0, ge=0, lt=1e7, allow_inf_nan=False)
    charges_monthly: float = Field(default=100.0, ge=0, lt=1e6, allow_inf_nan=False)
    maintenance_pct: float = Field(default=1.0, ge=0, le=10, allow_inf_nan=False)
    price_growth_pct: float = Field(default=2.0, ge=-20, le=20, allow_inf_nan=False)
    monthly_rent: float = Field(ge=0, lt=1e6, allow_inf_nan=False)
    rent_growth_pct: float = Field(default=2.0, ge=-20, le=20, allow_inf_nan=False)
    return_pct: float = Field(default=4.0, ge=-50, le=50, allow_inf_nan=False)
    tax_pct: float | None = Field(default=None, ge=0, le=100, allow_inf_nan=False)  # défaut : PFU de l'année
    selling_cost_pct: float = Field(default=5.0, ge=0, le=30, allow_inf_nan=False)
    horizon_years: int = Field(default=20, ge=1, le=50)


class BuyOrRentAssumptions(BaseModel):
    """Hypothèses utilisées, renvoyées avec le résultat pour qu'il ne soit jamais lu sans elles."""

    price: float
    down_payment: float
    notary_pct: float
    loan_rate_pct: float
    loan_years: int
    property_tax_yearly: float
    charges_monthly: float
    maintenance_pct: float
    price_growth_pct: float
    monthly_rent: float
    rent_growth_pct: float
    return_pct: float
    tax_pct: float
    selling_cost_pct: float
    horizon_years: int


class YearPointRead(BaseModel):
    year: int
    buy: float
    rent: float


class BuyOrRentResult(BaseModel):
    assumptions: BuyOrRentAssumptions
    initial_capital: float  # apport + frais de notaire
    loan_amount: float
    monthly_payment: float
    owner_monthly_cost: float
    final_buy: float
    final_rent: float
    difference: float  # acheter − louer
    advantage: float  # |acheter − louer|
    winner: Literal["buy", "rent", "tie"]
    break_even_years: int | None
    points: list[YearPointRead]
