
from typing import TYPE_CHECKING, Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.controllers.deps import get_db
from app.schemas.budget_tools import ModifiedCount
from app.schemas.categorization_rule import CategorizationRuleCreate, CategorizationRuleRead, CategorizationRuleUpdate
from app.services.budget import categorization_rules as service

if TYPE_CHECKING:
    from app.models.categorization_rule import CategorizationRule

router = APIRouter(prefix="/categorization-rules", tags=["categorization-rules"])


@router.get("/", response_model=list[CategorizationRuleRead])
def list_rules(db: Session = Depends(get_db)) -> "list[CategorizationRule]":
    return service.list_rules(db)


@router.post("/", response_model=CategorizationRuleRead, status_code=201)
def create_rule(payload: CategorizationRuleCreate, db: Session = Depends(get_db)) -> "CategorizationRule":
    return service.create_rule(db, payload)


@router.patch("/{rule_id}", response_model=CategorizationRuleRead)
def update_rule(rule_id: int, payload: CategorizationRuleUpdate, db: Session = Depends(get_db)) -> "CategorizationRule":
    return service.update_rule(db, rule_id, payload)


@router.delete("/{rule_id}", status_code=204)
def delete_rule(rule_id: int, db: Session = Depends(get_db)) -> None:
    service.delete_rule(db, rule_id)


@router.post("/{rule_id}/apply", response_model=ModifiedCount)
def apply_rule(rule_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    return service.apply_rule(db, rule_id)


@router.post("/apply-all", status_code=200, response_model=ModifiedCount)
def apply_rules_to_transactions(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Applique les règles aux transactions existantes (catégorie jamais écrasée, soldes recalculés)."""
    return service.apply_rules_to_transactions(db)
