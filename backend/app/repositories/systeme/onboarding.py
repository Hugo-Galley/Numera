from sqlalchemy.orm import Session

from app.models.account import Account
from app.models.category import Category


def has_accounts(db: Session) -> bool:
    return db.query(Account.id).first() is not None


def category_names(db: Session) -> set[str]:
    return {name for (name,) in db.query(Category.name).all()}
