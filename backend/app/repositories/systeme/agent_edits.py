"""Journal des modifications d'un agent : photo des colonnes surveillées, écriture et lecture du journal."""
from collections import defaultdict
from datetime import datetime
from typing import Any

from sqlalchemy import Connection, delete, func, select
from sqlalchemy.orm import Session, selectinload

from app.db.base import Base
from app.domain.agent_edits import INVESTMENTS, TRANSACTIONS, Row, Snapshot
from app.models.account import Account
from app.models.agent_edit import AgentEdit, AgentEditChange
from app.models.categorization_rule import CategorizationRule
from app.models.category import Category
from app.models.category_group import CategoryGroup
from app.models.investment_transaction import InvestmentTransaction
from app.models.merchant import Merchant, MerchantAlias
from app.models.tag import Tag, transaction_tags
from app.models.transaction import Transaction
from app.models.transaction_split import TransactionSplit

_LINK = ("is_transfer", "is_transfer_ignored", "linked_transaction_id", "link_origin", "transfer_rule_id")
# Tout ce qu'une action d'agent peut changer, directement ou non. `running_balance` n'y est pas : il se recalcule.
TRANSACTION_COLUMNS = (
    "date", "month_label", "type", "original_type", "amount", "original_amount", "currency", "category_id", "merchant_id", "note",
    "is_exceptional", "linked_investment_transaction_id", *_LINK)

MODELS: dict[str, Any] = {
    TRANSACTIONS: Transaction, INVESTMENTS: InvestmentTransaction, "categories": Category, "tags": Tag, "merchants": Merchant,
    "merchant_aliases": MerchantAlias, "categorization_rules": CategorizationRule,
}

# Tables citées par leur nom dans le journal, sans qu'un agent puisse les modifier
_NAMED: dict[str, Any] = {**MODELS, "category_groups": CategoryGroup}


def begin_exclusive(connection: Connection) -> None:
    """Ouvre la transaction en prenant tout de suite le verrou d'écriture.

    Le pilote SQLite de Python n'ouvre sa transaction qu'à la première écriture, ce qui fausse les points de sauvegarde :
    sa gestion automatique est coupée, `release_driver` la rétablit."""
    if connection.dialect.name != "sqlite":
        return
    driver: Any = connection.connection.driver_connection
    driver.isolation_level = None
    connection.exec_driver_sql("BEGIN IMMEDIATE")


def release_driver(connection: Connection) -> None:
    if connection.dialect.name == "sqlite":
        driver: Any = connection.connection.driver_connection
        driver.isolation_level = ""


def _plain(value: Any) -> Any:
    return value.isoformat() if isinstance(value, datetime) else value


def _rows(db: Session, model: Any, columns: tuple[str, ...]) -> dict[int, Row]:
    query = select(model.id, *(getattr(model, c) for c in columns))
    return {row[0]: {c: _plain(v) for c, v in zip(columns, row[1:], strict=True)} for row in db.execute(query)}


def snapshot(db: Session) -> Snapshot:
    """Valeurs actuelles de toutes les lignes surveillées, lues par colonnes."""
    transactions = _rows(db, Transaction, TRANSACTION_COLUMNS)
    tags: dict[int, list[int]] = defaultdict(list)
    for tx_id, tag_id in db.execute(select(transaction_tags.c.transaction_id, transaction_tags.c.tag_id).order_by(transaction_tags.c.tag_id)):
        tags[tx_id].append(tag_id)
    splits: dict[int, list[Row]] = defaultdict(list)
    query = select(TransactionSplit.transaction_id, TransactionSplit.category_id, TransactionSplit.amount, TransactionSplit.note)
    for tx_id, category_id, amount, note in db.execute(query.order_by(TransactionSplit.id)):
        splits[tx_id].append({"category_id": category_id, "amount": amount, "note": note})
    for tx_id, row in transactions.items():
        row["tags"], row["splits"] = tags.get(tx_id, []), splits.get(tx_id, [])
    catalogue = {
        name: _rows(db, model, tuple(c.key for c in model.__table__.columns if c.key != "id"))
        for name, model in MODELS.items() if name not in (TRANSACTIONS, INVESTMENTS)
    }
    return {TRANSACTIONS: transactions, INVESTMENTS: _rows(db, InvestmentTransaction, _LINK), **catalogue}


def leg_context(db: Session, entity: str, ids: list[int]) -> dict[int, tuple[str | None, datetime, str]]:
    """Libellé, date et devise du compte de lignes `transactions` ou `investment_transactions`."""
    model = MODELS[entity]
    label = Transaction.merchant if entity == TRANSACTIONS else InvestmentTransaction.note
    query = select(model.id, label, model.date, Account.currency).join(Account, Account.id == model.account_id).where(model.id.in_(ids))
    return {row[0]: (row[1], row[2], row[3]) for row in db.execute(query)}


def names(db: Session, entity: str) -> dict[int, str]:
    model = _NAMED[entity]
    return {row[0]: row[1] for row in db.execute(select(model.id, model.name))}


def missing_ids(db: Session, entity: str, ids: list[int]) -> list[int]:
    model = MODELS[entity]
    return sorted(set(ids) - set(db.scalars(select(model.id).where(model.id.in_(ids)))))


def has_initial_balance(db: Session, ids: list[int]) -> bool:
    return db.scalar(select(Transaction.id).where(Transaction.id.in_(ids), Transaction.type == "Solde Initial").limit(1)) is not None


def row(db: Session, entity: str, row_id: int) -> Any:
    return db.get(MODELS[entity], row_id)


def is_referenced(db: Session, entity: str, row_id: int) -> bool:
    """Une autre ligne de la base pointe-t-elle vers celle-ci (toute clé étrangère, table présente ou future) ?"""
    for table in Base.metadata.tables.values():
        for column in table.columns:
            if any(fk.column.table.name == entity for fk in column.foreign_keys) and db.execute(
                    select(column).where(column == row_id).limit(1)).first():
                return True
    return False


def add_edit(db: Session, edit: AgentEdit) -> None:
    db.add(edit)
    db.flush()


def page(db: Session, limit: int, offset: int) -> tuple[list[AgentEdit], int]:
    items = db.scalars(select(AgentEdit).order_by(AgentEdit.id.desc()).limit(limit).offset(offset)).all()
    return list(items), db.scalar(select(func.count(AgentEdit.id))) or 0


def get(db: Session, edit_id: int) -> AgentEdit | None:
    return db.get(AgentEdit, edit_id)


def newest_first(db: Session, ids: list[int]) -> list[AgentEdit]:
    query = select(AgentEdit).where(AgentEdit.id.in_(ids)).options(selectinload(AgentEdit.changes)).order_by(AgentEdit.id.desc())
    return list(db.scalars(query))


def delete_before(db: Session, limit: datetime) -> None:
    old = select(AgentEdit.id).where(AgentEdit.created_at < limit)
    db.execute(delete(AgentEditChange).where(AgentEditChange.edit_id.in_(old)))
    db.execute(delete(AgentEdit).where(AgentEdit.created_at < limit))
