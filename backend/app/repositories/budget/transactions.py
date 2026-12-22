from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import and_, case, func, or_
from sqlalchemy.orm import Query, Session

from app.models.account import Account
from app.models.category import Category
from app.models.investment_transaction import InvestmentTransaction
from app.models.merchant import Merchant
from app.models.tag import Tag
from app.models.transaction import Transaction
from app.models.transaction_split import TransactionSplit
from app.repositories.analytics.common import ticket_restaurant_account_ids
from app.repositories.comptes.balances import own_account
from app.repositories.types import QueryT
from app.schemas.transaction_filters import TransactionFilters


def get(db: Session, transaction_id: int) -> Transaction | None:
    return db.query(Transaction).filter(Transaction.id == transaction_id).first()


def distinct_merchants(db: Session) -> list[str]:
    rows = db.query(Transaction.merchant).distinct().order_by(Transaction.merchant.asc()).all()
    return [m[0] for m in rows if m[0]]


def _column_filters(db: Session, query: Query[Any], f: TransactionFilters) -> Query[Any]:
    if f.account_id is not None:
        query = query.filter(Transaction.account_id == f.account_id)
    if f.category_id is not None:
        # Une dépense découpée apparaît sous chacune des catégories de ses parts
        split_tx_ids = db.query(TransactionSplit.transaction_id).filter(TransactionSplit.category_id == f.category_id)
        query = query.filter(or_(Transaction.category_id == f.category_id, Transaction.id.in_(split_tx_ids)))
    if f.type is not None:
        query = query.filter(Transaction.type == f.type)
    if f.merchant is not None:
        query = query.filter(Transaction.merchant.ilike(f"%{f.merchant}%"))
    if f.min_amount is not None:
        query = query.filter(Transaction.amount >= f.min_amount)
    if f.max_amount is not None:
        query = query.filter(Transaction.amount <= f.max_amount)
    if f.start_date is not None:
        query = query.filter(Transaction.date >= f.start_date)
    if f.end_date is not None:
        query = query.filter(Transaction.date <= f.end_date)
    if f.is_transfer is not None:
        query = query.filter(Transaction.is_transfer == f.is_transfer)
    if f.uncategorized:
        query = query.filter(Transaction.category_id.is_(None))
    return query


def with_search(query: QueryT, search: str) -> QueryT:
    """Recherche texte de la liste des transactions : marchand, note, type ou nom de catégorie (source unique)."""
    pattern = f"%{search}%"
    return query.outerjoin(Category, Transaction.category_id == Category.id).filter(
        or_(
            Transaction.merchant.ilike(pattern),
            Transaction.note.ilike(pattern),
            Transaction.type.ilike(pattern),
            Category.name.ilike(pattern),
        )
    )


def _join_filters(db: Session, query: Query[Any], f: TransactionFilters) -> Query[Any]:
    if f.tag_ids:
        query = query.join(Transaction.tags).filter(Tag.id.in_(f.tag_ids))
    if f.search:
        query = with_search(query, f.search)
    if f.merchant_name is not None:
        query = query.outerjoin(Merchant, Transaction.merchant_id == Merchant.id).filter(
            func.coalesce(Merchant.name, Transaction.merchant) == f.merchant_name
        )
    if f.budget_scope:
        query = query.join(Account, Transaction.account_id == Account.id).filter(Account.type.in_(["courant", "epargne"]))
        if f.account_id is None:
            query = query.filter(own_account())  # même périmètre que les totaux du budget
        tr_accounts = ticket_restaurant_account_ids(db)
        if tr_accounts:
            query = query.filter(Transaction.account_id.notin_(tr_accounts))
    return query


def _month_filter(query: Query[Any], f: TransactionFilters) -> Query[Any]:
    if f.month is None or f.year is None:
        return query
    if f.period:  # mois de paie, comme les analytics
        start, end = f.period_start, f.period_end
    else:
        start = datetime(f.year, f.month, 1)
        end = datetime(f.year + (1 if f.month == 12 else 0), 1 if f.month == 12 else f.month + 1, 1)
    return query.filter(and_(Transaction.date >= start, Transaction.date < end))


def _filtered_query(db: Session, f: TransactionFilters, *entities: Any) -> Query[Any]:
    query = db.query(*entities) if entities else db.query(Transaction)
    query = _column_filters(db, query, f)
    query = _join_filters(db, query, f)
    return _month_filter(query, f)


def amounts_filtered(db: Session, f: TransactionFilters) -> list[tuple[int, float, float, int]]:
    """(id, montant, remboursement imputé, compte) des transactions filtrées, sans doublon (lecture par colonnes)."""
    query = _filtered_query(db, f, Transaction.id, Transaction.amount, Transaction.reimbursement_offset, Transaction.account_id)
    return [(tx_id, float(amount), float(offset or 0.0), account_id) for tx_id, amount, offset, account_id in query.distinct().all()]


def account_currencies(db: Session, account_ids: set[int]) -> set[str]:
    """Devises distinctes des comptes donnés."""
    if not account_ids:
        return set()
    return {c for (c,) in db.query(Account.currency).filter(Account.id.in_(account_ids)).distinct().all()}


def split_parts(db: Session, tx_ids: list[int], category_id: int) -> dict[int, float]:
    """Pour les transactions découpées parmi `tx_ids` : somme des parts affectées à `category_id` (0 si aucune)."""
    if not tx_ids:
        return {}
    rows = (
        db.query(
            TransactionSplit.transaction_id,
            func.coalesce(func.sum(case((TransactionSplit.category_id == category_id, TransactionSplit.amount), else_=0.0)), 0.0),
        )
        .filter(TransactionSplit.transaction_id.in_(tx_ids))
        .group_by(TransactionSplit.transaction_id)
        .all()
    )
    return {tx_id: float(part) for tx_id, part in rows}


def filtered(db: Session, f: TransactionFilters, skip: int, limit: int) -> list[Transaction]:
    """Transactions filtrées, de la plus récente à la plus ancienne."""
    query = _filtered_query(db, f)
    return query.order_by(Transaction.date.desc(), Transaction.id.desc()).offset(skip).limit(limit).all()


def get_many(db: Session, ids: list[int]) -> list[Transaction]:
    return db.query(Transaction).filter(Transaction.id.in_(ids)).all()


def get_investment(db: Session, investment_transaction_id: int) -> InvestmentTransaction | None:
    from app.models.investment_transaction import InvestmentTransaction

    return db.query(InvestmentTransaction).filter(InvestmentTransaction.id == investment_transaction_id).first()


def tags_by_ids(db: Session, tag_ids: list[int]) -> list[Tag]:
    return db.query(Tag).filter(Tag.id.in_(tag_ids)).all()


def other_initial_balance(db: Session, account_id: int, exclude_id: int | None) -> Transaction | None:
    return db.query(Transaction).filter(
        Transaction.account_id == account_id,
        Transaction.type == "Solde Initial",
        Transaction.id != (exclude_id or -1),
    ).first()


def earliest_other(db: Session, account_id: int, exclude_id: int | None) -> Transaction | None:
    return (
        db.query(Transaction)
        .filter(Transaction.account_id == account_id, Transaction.id != (exclude_id or -1))
        .order_by(Transaction.date.asc(), Transaction.id.asc())
        .first()
    )


def add(db: Session, tx: Transaction) -> None:
    db.add(tx)
    db.flush()


def delete(db: Session, tx: Transaction) -> None:
    db.delete(tx)


def bank_match_candidates(db: Session, account_id: int, tx_type: str, amount: float, around: datetime,
                          bank_lines: bool) -> list[Transaction]:
    """Lignes du compte de même type et montant (au centime) à 6 jours près, d'un côté du rapprochement saisie /
    banque (`domain/bank_matching.py` affine au jour) : `bank_lines` → opérations bancaires pas encore fusionnées ;
    sinon saisies sans référence bancaire, ni écartées, ni provisoires."""
    side = (
        and_(Transaction.external_ref.is_not(None), Transaction.bank_merge.is_(None)) if bank_lines
        else and_(Transaction.external_ref.is_(None), Transaction.bank_match_ignored.is_(False),
                  Transaction.is_provisional.is_(False))
    )
    margin = timedelta(days=6)
    return (
        db.query(Transaction)
        .filter(
            Transaction.account_id == account_id,
            Transaction.type == tx_type,
            Transaction.amount.between(round(amount, 2) - 0.005, round(amount, 2) + 0.005),
            Transaction.date >= around - margin,
            Transaction.date < around + margin,
            side,
        )
        .all()
    )


def foreign_match_candidates(db: Session, account_id: int, tx_type: str, amount: float, around: datetime,
                             tolerance: float) -> list[Transaction]:
    """Saisies en devise (autre que celle du compte), sans référence bancaire ni écartées ni provisoires, dont le
    montant converti est à `tolerance` près celui du débit, à 6 jours près (`match_foreign` affine)."""
    margin = timedelta(days=6)
    return (
        db.query(Transaction)
        .join(Account, Account.id == Transaction.account_id)
        .filter(
            Transaction.account_id == account_id,
            Transaction.type == tx_type,
            Transaction.currency != Account.currency,
            Transaction.amount.between(amount * (1 - tolerance), amount * (1 + tolerance)),
            Transaction.date >= around - margin,
            Transaction.date < around + margin,
            Transaction.external_ref.is_(None),
            Transaction.bank_match_ignored.is_(False),
            Transaction.is_provisional.is_(False),
        )
        .all()
    )
