from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.controllers.deps import get_db
from app.schemas.onboarding import CategoryPresetApply, CategoryPresetResult, OnboardingRead, OnboardingUpdate
from app.services.systeme import onboarding as service

router = APIRouter(prefix="/onboarding", tags=["onboarding"])


@router.get("", response_model=OnboardingRead)
def get_onboarding(db: Session = Depends(get_db)) -> dict[str, Any]:
    return service.get_onboarding(db)


@router.put("", response_model=OnboardingRead)
def update_onboarding(payload: OnboardingUpdate, db: Session = Depends(get_db)) -> dict[str, Any]:
    return service.update_onboarding(db, payload.model_dump(exclude_unset=True))


@router.post("/categories", response_model=CategoryPresetResult)
def apply_category_preset(payload: CategoryPresetApply, db: Session = Depends(get_db)) -> dict[str, int]:
    """Ajoute les catégories du jeu choisi qui manquent (idempotent, ne touche à aucune existante)."""
    return {"created": service.apply_category_preset(db, payload.preset)}
