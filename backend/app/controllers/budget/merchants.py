"""Noms affichés des marchands, en lecture seule : ils se donnent et se changent dans les règles de classement."""
from typing import TYPE_CHECKING, Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.controllers import deps
from app.schemas.budget_tools import UnnormalizedLabel
from app.schemas.merchant import MerchantRead
from app.services.budget import merchants as service

if TYPE_CHECKING:
    from app.models.merchant import Merchant

router = APIRouter(prefix="/merchants", tags=["merchants"])


@router.get("", response_model=list[MerchantRead])
def get_merchants(
    db: Session = Depends(deps.get_db),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=1000, ge=1, le=5000),
    search: str | None = None
) -> "list[Merchant]":
    return service.get_merchants(db, skip, limit, search)


@router.get("/suggestions/unnormalized", response_model=list[UnnormalizedLabel])
def get_unnormalized_merchant_labels(db: Session = Depends(deps.get_db), min_count: int = 5) -> list[dict[str, Any]]:
    """Libellés bancaires fréquents qui n'ont pas encore de nom affiché."""
    return service.get_unnormalized_merchant_labels(db, min_count)


@router.get("/{merchant_id}", response_model=MerchantRead)
def get_merchant(merchant_id: int, db: Session = Depends(deps.get_db)) -> "Merchant":
    return service.get_merchant(db, merchant_id)
