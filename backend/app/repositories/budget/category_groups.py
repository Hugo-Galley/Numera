from sqlalchemy.orm import Session

from app.models.category_group import CategoryGroup


def list_all(db: Session) -> list[CategoryGroup]:
    return db.query(CategoryGroup).order_by(CategoryGroup.id).all()


def get(db: Session, group_id: int) -> CategoryGroup | None:
    return db.get(CategoryGroup, group_id)


def add(db: Session, group: CategoryGroup) -> None:
    db.add(group)
    db.flush()


def delete(db: Session, group: CategoryGroup) -> None:
    """Ses catégories restent, sans groupe (`ON DELETE SET NULL`)."""
    db.delete(group)
