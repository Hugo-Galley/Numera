import datetime as dt
from typing import Literal

from pydantic import BaseModel

from app.schemas.loan import PrepaymentMode


class PrepayOrInvestAssumptions(BaseModel):
    """Hypothèses utilisées, renvoyées avec le résultat pour qu'il ne soit jamais lu sans elles."""

    amount: float
    date: dt.date
    mode: PrepaymentMode
    penalty_pct: float  # indemnités de remboursement anticipé, % du capital remboursé
    annual_return_pct: float  # rendement brut annuel du placement
    tax_pct: float  # impôt forfaitaire sur la plus-value du placement


class NetWorthPointRead(BaseModel):
    date: dt.date
    prepay: float
    invest: float


class PrepayOrInvestResult(BaseModel):
    assumptions: PrepayOrInvestAssumptions
    amount_applied: float  # plafonné au capital restant dû
    penalty: float
    max_penalty: float
    interest_saved: float
    months_saved: int
    final_prepay: float
    final_invest: float
    difference: float  # investir − rembourser
    advantage: float  # |investir − rembourser|
    winner: Literal["prepay", "invest", "tie"]
    break_even_return_pct: float | None
    points: list[NetWorthPointRead]
