from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.controllers.deps import get_db
from app.schemas.buy_or_rent import BuyOrRentQuery, BuyOrRentResult
from app.services.analytics import buy_or_rent as service

router = APIRouter()


@router.get("/buy-or-rent", response_model=BuyOrRentResult)
def buy_or_rent(query: Annotated[BuyOrRentQuery, Query()], db: Session = Depends(get_db)) -> BuyOrRentResult:
    """Acheter ou louer : patrimoine net comparé année par année (simulation, rien n'est enregistré)."""
    return service.simulate(db, query)
