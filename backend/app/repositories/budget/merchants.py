from sqlalchemy import Row, func, select
from sqlalchemy.orm import Session

from app.models.category import Category
from app.models.merchant import Merchant, MerchantAlias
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


def taken_aliases(db: Session, labels: list[str]) -> list[str]:
    return list(db.scalars(select(MerchantAlias.label).where(MerchantAlias.label.in_(labels))).all())


def get_alias(db: Session, alias_id: int) -> MerchantAlias | None:
    return db.get(MerchantAlias, alias_id)


def all_aliases(db: Session) -> list[MerchantAlias]:
    return list(db.scalars(select(MerchantAlias)).all())


def add(db: Session, obj: Merchant | MerchantAlias) -> None:
    db.add(obj)
    db.flush()


def delete(db: Session, obj: Merchant | MerchantAlias) -> None:
    db.delete(obj)


def link_unnormalized_transactions(db: Session, merchant_id: int, labels: list[str]) -> int:
    """Rattache au marchand les transactions encore non normalisées dont le libellé bancaire est un de ses alias."""
    if not labels:
        return 0
    return (
        db.query(Transaction)
        .filter(Transaction.merchant.in_(labels), Transaction.merchant_id.is_(None))
        .update({Transaction.merchant_id: merchant_id}, synchronize_session=False)
    )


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
