from sqlalchemy.orm import Session

from app.models.category import Category


def has_categories(db: Session) -> bool:
    return db.query(Category).first() is not None
