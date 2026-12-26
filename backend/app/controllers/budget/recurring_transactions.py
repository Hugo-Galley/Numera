from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.controllers.deps import get_db
from app.core.sync_bridge import run_async
from app.schemas.annual_switch import AnnualSwitchRequest, AnnualSwitchSimulation
from app.schemas.detected_subscription import DetectedAnswer, DetectedAnswerRead
from app.schemas.expected_recurring import ExpectedAnswer, ExpectedRecurringRead
from app.schemas.recurring_transaction import RecurringTransactionCreate, RecurringTransactionRead, RecurringTransactionUpdate
from app.schemas.types import MAX_AMOUNT
from app.services.budget import annual_switch, expected, subscription_detection
from app.services.budget import recurring_transactions as service

router = APIRouter(prefix="/recurring-transactions", tags=["recurring-transactions"])


@router.post("/trigger", response_model=int)
def trigger_generation(db: Session = Depends(get_db)) -> int:
    """Manually trigger the generation of recurring transactions."""
    return run_async(service.trigger_generation(db))


@router.get("/", response_model=list[RecurringTransactionRead])
def read_recurring_transactions(
    db: Session = Depends(get_db),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=1000, ge=1, le=5000),  # défaut large : une troncature silencieuse masquait des lignes
) -> Any:
    return service.read_recurring_transactions(db, skip, limit)


@router.get("/expected", response_model=ExpectedRecurringRead)
def read_expected(db: Session = Depends(get_db)) -> ExpectedRecurringRead:
    """Comptes reliés à une banque : questions en attente, échéances non reçues, opérations reconnues."""
    return expected.read_expected(db)


@router.post("/detected/answer", response_model=DetectedAnswerRead)
def answer_detected(payload: DetectedAnswer, db: Session = Depends(get_db)) -> DetectedAnswerRead:
    """Dépense récurrente repérée : abonnement, autre récurrence, ou « non » (plus jamais demandé)."""
    return subscription_detection.answer_detected(db, payload)


@router.post("/{recurring_tx_id}/expected/answer", response_model=ExpectedRecurringRead)
def answer_expected(recurring_tx_id: int, payload: ExpectedAnswer, db: Session = Depends(get_db)) -> ExpectedRecurringRead:
    """« Oui, c'est cette récurrence » ou « Non » ; la réponse sert pour les mois suivants."""
    return run_async(expected.answer(db, recurring_tx_id, payload))


@router.delete("/expected/{transaction_id}", response_model=ExpectedRecurringRead)
def detach_expected(transaction_id: int, db: Session = Depends(get_db)) -> ExpectedRecurringRead:
    """Détache une opération reconnue à tort."""
    return expected.detach(db, transaction_id)


@router.post("/", response_model=RecurringTransactionRead)
def create_recurring_transaction(*, db: Session = Depends(get_db), recurring_tx_in: RecurringTransactionCreate) -> Any:
    return run_async(service.create_recurring_transaction(db, recurring_tx_in))


@router.patch("/{recurring_tx_id}", response_model=RecurringTransactionRead)
def update_recurring_transaction(
    *, db: Session = Depends(get_db), recurring_tx_id: int, recurring_tx_in: RecurringTransactionUpdate,
) -> Any:
    return run_async(service.update_recurring_transaction(db, recurring_tx_id, recurring_tx_in))


@router.delete("/{recurring_tx_id}")
def delete_recurring_transaction(*, db: Session = Depends(get_db), recurring_tx_id: int) -> Any:
    return service.delete_recurring_transaction(db, recurring_tx_id)


@router.get("/{recurring_tx_id}/annual-switch", response_model=AnnualSwitchSimulation)
def simulate_annual_switch(
    *, db: Session = Depends(get_db), recurring_tx_id: int,
    annual_amount: float = Query(gt=0, lt=MAX_AMOUNT), remaining_amount: float = Query(default=0.0, ge=0, lt=MAX_AMOUNT),
) -> Any:
    """Simule le passage d'un abonnement mensuel au paiement annuel (économie, verdict)."""
    return annual_switch.simulate(db, recurring_tx_id, annual_amount, remaining_amount)


@router.post("/{recurring_tx_id}/annual-switch", response_model=RecurringTransactionRead)
def switch_to_annual(*, db: Session = Depends(get_db), recurring_tx_id: int, data: AnnualSwitchRequest) -> Any:
    """Passe la récurrence mensuelle au paiement annuel."""
    return run_async(annual_switch.switch_to_annual(db, recurring_tx_id, data))
