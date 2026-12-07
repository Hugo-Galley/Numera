from typing import Annotated

from fastapi import APIRouter, Query

from app.schemas.buy_or_rent import BuyOrRentAssumptions, BuyOrRentResult
from app.services.analytics import buy_or_rent as service

router = APIRouter()


@router.get("/buy-or-rent", response_model=BuyOrRentResult)
def buy_or_rent(assumptions: Annotated[BuyOrRentAssumptions, Query()]) -> BuyOrRentResult:
    """Acheter ou louer : patrimoine net comparé année par année (simulation, rien n'est enregistré)."""
    return service.simulate(assumptions)
