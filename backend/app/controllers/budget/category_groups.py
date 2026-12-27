from typing import TYPE_CHECKING

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.controllers.deps import get_db
from app.schemas.category_group import CategoryGroupCreate, CategoryGroupRead, CategoryGroupUpdate
from app.services.budget import category_groups as service

if TYPE_CHECKING:
    from app.models.category_group import CategoryGroup

router = APIRouter(prefix="/category-groups", tags=["categories"])


@router.get("", response_model=list[CategoryGroupRead])
def list_category_groups(db: Session = Depends(get_db)) -> "list[CategoryGroup]":
    return service.list_groups(db)


@router.post("", response_model=CategoryGroupRead, status_code=201)
def create_category_group(payload: CategoryGroupCreate, db: Session = Depends(get_db)) -> "CategoryGroup":
    return service.create_group(db, payload)


@router.patch("/{group_id}", response_model=CategoryGroupRead)
def update_category_group(group_id: int, payload: CategoryGroupUpdate, db: Session = Depends(get_db)) -> "CategoryGroup":
    return service.update_group(db, group_id, payload)


@router.delete("/{group_id}", status_code=204)
def delete_category_group(group_id: int, db: Session = Depends(get_db)) -> None:
    service.delete_group(db, group_id)
