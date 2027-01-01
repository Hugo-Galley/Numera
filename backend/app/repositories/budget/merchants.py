from sqlalchemy import Row, func, select
from sqlalchemy.orm import Session

from app.models.category import Category
from app.models.merchant import Merchant
from app.models.transaction import Transaction
from app.repositories.analytics.common import not_savings_category


def list_page(db: Session, skip: int, limit: int, search: str | None) -> list[Merchant]:
    query = select(Merchant)
    if search:
        query = query.where(Merchant.name.ilike(f"%{search}%"))
    return list(db.scalars(query.offset(skip).limit(limit)).all())


def get(db: Session, merchant_id: int) -> Merchant | None:
    return db.get(Merchant, merchant_id)


def get_by_name(db: Session, name: str) -> Merchant | None:
    return db.scalar(select(Merchant).where(Merchant.name == name))


def name_taken(db: Session, name: str) -> bool:
    return db.scalar(select(Merchant.id).where(Merchant.name == name)) is not None


def add(db: Session, obj: Merchant) -> None:
    db.add(obj)
    db.flush()


def unnormalized_labels(db: Session, min_count: int) -> list[Row[str, int]]:
    # Les flux internes (virements, alimentations d'épargne/investissement) ne sont pas des marchands
    query = (
        select(Transaction.merchant, func.count(Transaction.id).label("count"))
        .outerjoin(Category, Transaction.category_id == Category.id)
        .where(Transaction.merchant_id == None)
        .where(Transaction.is_transfer == False)
        .where(not_savings_category())
        .group_by(Transaction.merchant)
        .having(func.count(Transaction.id) >= min_count)
        .order_by(func.count(Transaction.id).desc())
    )
    return list(db.execute(query).all())
