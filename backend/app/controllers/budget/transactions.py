from datetime import datetime
from typing import TYPE_CHECKING, Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.controllers.deps import get_db
from app.core.sync_bridge import run_async
from app.schemas.budget_tools import PotentialTransfer
from app.schemas.common import StatusResponse
from app.schemas.transaction import (
    BankMatchRead,
    TransactionBulkDelete,
    TransactionBulkDeleteResult,
    TransactionBulkUpdate,
    TransactionCreate,
    TransactionRead,
    TransactionSplitsUpdate,
    TransactionsTotal,
    TransactionUpdate,
    TransferCandidate,
    TransferCounterpartCreate,
    TransferCounterpartRead,
)
from app.schemas.transaction_filters import TransactionFilters
from app.services.budget import bank_merge
from app.services.budget import transaction_links as links
from app.services.budget import transaction_writes as writes
from app.services.budget import transactions as service

if TYPE_CHECKING:
    from app.models.transaction import Transaction

router = APIRouter(prefix="/transactions", tags=["transactions"])


@router.get("/merchants", response_model=list[str])
def list_merchants(db: Session = Depends(get_db)) -> list[str]:
    return service.list_merchants(db)


def transaction_filters(
    account_id: int | None = Query(default=None),
    category_id: int | None = Query(default=None),
    type: str | None = Query(default=None),
    merchant: str | None = Query(default=None),
    month: int | None = Query(default=None, ge=1, le=12),
    year: int | None = Query(default=None, ge=2000, le=2200),
    min_amount: float | None = Query(default=None),
    max_amount: float | None = Query(default=None),
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
    is_transfer: bool | None = Query(default=None),
    tag_ids: list[int] | None = Query(default=None),
    search: str | None = Query(default=None),
    uncategorized: bool = Query(default=False),
    merchant_name: str | None = Query(default=None, description="Nom canonique exact (marchand normalisé, sinon libellé)"),
    period: bool = Query(default=False, description="month/year = mois de paie (comme les analytics) au lieu du mois civil"),
    budget_scope: bool = Query(default=False, description="Périmètre des flux du budget : courant/épargne hors tickets restaurant"),
) -> TransactionFilters:
    return TransactionFilters(
        account_id=account_id, category_id=category_id, type=type, merchant=merchant, month=month, year=year,
        min_amount=min_amount, max_amount=max_amount, start_date=start_date, end_date=end_date,
        is_transfer=is_transfer, tag_ids=tag_ids, search=search, uncategorized=uncategorized,
        merchant_name=merchant_name, period=period, budget_scope=budget_scope,
    )


@router.get("/bank-match", response_model=BankMatchRead)
def bank_match(
    account_id: int, date: datetime, type: str, amount: float, merchant: str = "", db: Session = Depends(get_db)
) -> BankMatchRead:
    """Saisie en cours : opération bancaire déjà reçue qu'elle recouvre, avec la confiance du rapprochement."""
    confidence, candidate = bank_merge.bank_match(db, account_id, date, type, amount, merchant)
    return BankMatchRead(confidence=confidence,
                         candidate=TransactionRead.model_validate(candidate) if candidate else None)


@router.post("/{transaction_id}/unmerge", response_model=TransactionRead)
def unmerge_transaction(transaction_id: int, db: Session = Depends(get_db)) -> "Transaction":
    """Sépare une saisie et l'opération bancaire rapprochée ; renvoie l'opération bancaire recréée."""
    return bank_merge.unmerge(db, transaction_id)


@router.post("/{transaction_id}/keep-both", status_code=204)
def keep_both(transaction_id: int, db: Session = Depends(get_db)) -> None:
    """Doublon possible écarté : l'opération bancaire et la saisie restent séparées."""
    bank_merge.keep_both(db, transaction_id)


@router.post("/{transaction_id}/merge-duplicate", response_model=TransactionRead)
def merge_duplicate(transaction_id: int, db: Session = Depends(get_db)) -> "Transaction":
    """Doublon possible confirmé : la saisie absorbe l'opération bancaire ; renvoie la saisie."""
    return bank_merge.merge_duplicate(db, transaction_id)


@router.get("", response_model=list[TransactionRead])
def list_transactions(
    filters: TransactionFilters = Depends(transaction_filters),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=1000),
    db: Session = Depends(get_db),
) -> list[TransactionRead]:
    return service.list_transactions(db, filters, skip, limit)


@router.get("/total", response_model=TransactionsTotal)
def total_transactions(filters: TransactionFilters = Depends(transaction_filters), db: Session = Depends(get_db)) -> dict[str, Any]:
    """Mêmes filtres que la liste, sans pagination : nombre et total net des transactions."""
    return service.total_transactions(db, filters)


@router.get("/potential-transfers", response_model=list[PotentialTransfer])
def find_potential_transfers(
    days_tolerance: int = Query(default=5, ge=0, le=30),
    amount_tolerance_pct: float = Query(default=1.0, ge=0, le=50),
    months: int = Query(default=0, ge=0, le=240, description="0 = tout l'historique"),
    db: Session = Depends(get_db)
) -> list[dict[str, Any]]:
    """Suggestions de virements internes (appariement 1 pour 1, égalités marquées `ambiguous`)."""
    return run_async(service.find_potential_transfers(db, days_tolerance, amount_tolerance_pct, months))


@router.get("/{transaction_id}/transfer-candidates", response_model=list[TransferCandidate])
def transfer_candidates(
    transaction_id: int,
    days: int = Query(default=15, ge=0, le=60),
    amount_tolerance_pct: float = Query(default=5.0, ge=0, le=100),
    account_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """Candidates classées pour relier cette ligne à un virement interne (liaison manuelle)."""
    return run_async(service.transfer_candidates(db, transaction_id, days, amount_tolerance_pct, account_id))


@router.post("/{transaction_id}/transfer-counterpart", response_model=TransferCounterpartRead, status_code=201)
def create_transfer_counterpart(
    transaction_id: int, payload: TransferCounterpartCreate, db: Session = Depends(get_db)
) -> TransferCounterpartRead:
    """Crée la contrepartie manquante d'une sortie sur un autre compte et la relie."""
    return run_async(links.create_transfer_counterpart(db, transaction_id, payload))


@router.post("/{transaction_id}/link/{other_id}", response_model=StatusResponse)
def link_transactions(
    transaction_id: int,
    other_id: int,
    type: str = Query(default="regular"),
    db: Session = Depends(get_db)
) -> dict[str, Any]:
    return links.link_transactions(db, transaction_id, other_id, type)


@router.post("/{transaction_id}/ignore", status_code=204)
def ignore_transfer(
    transaction_id: int,
    other_id: int | None = Query(default=None),
    type: str = Query(default="regular"),
    db: Session = Depends(get_db),
) -> None:
    """Écarte une suggestion de virement. Avec `other_id`, la ligne en face est écartée aussi."""
    links.ignore_transfer(db, transaction_id, other_id, type)


@router.post("/{transaction_id}/ignore-duplicate", status_code=204)
def ignore_duplicate(transaction_id: int, db: Session = Depends(get_db)) -> None:
    links.ignore_duplicate(db, transaction_id)


@router.post("/{transaction_id}/unlink", response_model=TransactionRead)
def unlink_transaction(transaction_id: int, db: Session = Depends(get_db)) -> "Transaction":
    return links.unlink_transaction(db, transaction_id)


@router.post("", response_model=TransactionRead, status_code=201)
def create_transaction(payload: TransactionCreate, db: Session = Depends(get_db)) -> "Transaction":
    return run_async(writes.create_transaction(db, payload))


@router.patch("/bulk", status_code=204)
def bulk_update_transactions(payload: TransactionBulkUpdate, db: Session = Depends(get_db)) -> None:
    writes.bulk_update_transactions(db, payload)


@router.post("/bulk-delete", response_model=TransactionBulkDeleteResult)
def bulk_delete_transactions(payload: TransactionBulkDelete, db: Session = Depends(get_db)) -> TransactionBulkDeleteResult:
    """Supprime plusieurs transactions dans une seule transaction SQL, puis recalcule les soldes."""
    return writes.bulk_delete_transactions(db, payload)


@router.put("/{transaction_id}/splits", response_model=TransactionRead)
def update_transaction_splits(transaction_id: int, payload: TransactionSplitsUpdate, db: Session = Depends(get_db)) -> "Transaction":
    """Découpe une dépense entre plusieurs catégories (liste vide = annuler le découpage)."""
    return writes.update_transaction_splits(db, transaction_id, payload)


@router.patch("/{transaction_id}", response_model=TransactionRead)
def update_transaction(transaction_id: int, payload: TransactionUpdate, db: Session = Depends(get_db)) -> "Transaction":
    return run_async(writes.update_transaction(db, transaction_id, payload))


@router.delete("/{transaction_id}", status_code=204)
def delete_transaction(transaction_id: int, db: Session = Depends(get_db)) -> None:
    writes.delete_transaction(db, transaction_id)
