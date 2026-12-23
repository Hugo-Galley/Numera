"""Virements internes saisis à la main : contrepartie, liaison, déliaison, suggestions écartées."""
from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleError, InvalidOperationError, NotFoundError
from app.core.i18n import tr
from app.models.leg import Leg
from app.models.transaction import Transaction
from app.repositories.budget import transactions as repo
from app.repositories.comptes import accounts as account_repo
from app.schemas.transaction import TransferCounterpartCreate, TransferCounterpartRead
from app.services.budget import reimbursements as remb
from app.services.budget.balances import recalculate_running_balances
from app.services.budget.transaction_writes import check_after_initial_balance
from app.services.budget.transactions import require
from app.services.budget.transfers import create_counterpart, link_pair, unlink_pair


async def create_transfer_counterpart(db: Session, transaction_id: int, payload: TransferCounterpartCreate) -> TransferCounterpartRead:
    """Crée la contrepartie manquante d'une sortie sur un autre compte et la relie."""
    tx = require(db, transaction_id)
    if tx.type != "Sortie":
        raise BusinessRuleError(tr("errors.counterpart_sortie_only"))
    if remb.has_reimbursement(db, tx.id):
        raise InvalidOperationError(tr("errors.reimbursed_cannot_transfer"))
    dest = account_repo.get(db, payload.account_id)
    if not dest:
        raise NotFoundError(tr("errors.account_not_found"))
    if dest.id == tx.account_id:
        raise BusinessRuleError(tr("errors.destination_other_account"))

    if dest.type != "investissement":
        check_after_initial_balance(db, dest.id, payload.date or tx.date)
    leg, kind = await create_counterpart(db, tx, dest, date=payload.date, amount=payload.amount)
    if kind == "regular":
        recalculate_running_balances(db, dest.id)
    db.commit()  # un seul commit, après le recalcul
    return TransferCounterpartRead(id=leg.id, type=kind)


def link_transactions(db: Session, transaction_id: int, other_id: int, type: str) -> dict[str, Any]:
    tx1 = require(db, transaction_id)
    if type not in ("regular", "investment"):
        raise BusinessRuleError(tr("errors.link_type"))
    if type == "regular" and other_id == transaction_id:
        raise BusinessRuleError(tr("errors.link_to_itself"))
    other: Leg | None
    if type == "regular":
        other = repo.get(db, other_id)
        if not other:
            raise NotFoundError(tr("errors.secondary_tx_not_found"))
    else:
        other = repo.get_investment(db, other_id)
        if not other:
            raise NotFoundError(tr("errors.investment_tx_not_found"))

    if remb.has_reimbursement(db, tx1.id) or (type == "regular" and remb.has_reimbursement(db, other.id)):
        raise InvalidOperationError(tr("errors.reimbursed_cannot_transfer"))
    link_pair(db, tx1, other, type, "manual")
    db.commit()
    return {"status": "ok"}


def ignore_transfer(db: Session, transaction_id: int, other_id: int | None, type: str) -> None:
    """Écarte une suggestion de virement. Avec `other_id`, la ligne en face est écartée aussi."""
    tx = require(db, transaction_id)
    tx.is_transfer_ignored = True
    if other_id is not None:
        other = repo.get_investment(db, other_id) if type == "investment" else repo.get(db, other_id)
        if other:
            other.is_transfer_ignored = True
    db.commit()


def ignore_duplicate(db: Session, transaction_id: int) -> None:
    require(db, transaction_id).is_duplicate_ignored = True
    db.commit()


def unlink_transaction(db: Session, transaction_id: int) -> Transaction:
    tx = require(db, transaction_id)
    unlink_pair(db, tx)
    db.commit()
    db.refresh(tx)
    return tx
