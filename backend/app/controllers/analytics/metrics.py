from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.controllers.deps import get_db
from app.core.sync_bridge import run_async
from app.schemas.metrics import (
    AccountFlowSummary,
    Calendar,
    CategorySpending,
    ExpensesByCategory,
    KpiHistoryPoint,
    MerchantSpending,
    MonthComparison,
    TagSpending,
    Timeseries,
    TopMerchants,
)
from app.schemas.types import MAX_ID, BoundedDatetime
from app.services.analytics import metrics as service

router = APIRouter()


@router.get("/tags", response_model=list[TagSpending])
def tags_analytics(
    month: int | None = Query(default=None, ge=1, le=12),
    year: int | None = Query(default=None, ge=2000, le=2200),
    start_date: BoundedDatetime | None = Query(default=None),
    end_date: BoundedDatetime | None = Query(default=None),
    account_id: int | None = Query(default=None, ge=1, le=MAX_ID),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    return run_async(service.compute_tags(db, month, year, start_date, end_date, account_id))


@router.get("/expenses-by-category", response_model=ExpensesByCategory)
def expenses_by_category(
    month: int = Query(ge=1, le=12),
    year: int = Query(ge=2000, le=2200),
    account_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return run_async(service.compute_expenses_by_category(db, month, year, account_id))


@router.get("/category-spending", response_model=CategorySpending)
def category_spending(
    year: int | None = Query(default=None, ge=2000, le=2200),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return run_async(service.compute_category_spending(db, year))


@router.get("/merchant-spending", response_model=MerchantSpending)
def merchant_spending(
    year: int | None = Query(default=None, ge=2000, le=2200),
    search: str = Query(default="", max_length=120),
    subscriptions: bool = Query(default=True, description="false : sans les paiements d'abonnement"),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return run_async(service.compute_merchant_spending(db, year, search, subscriptions))


@router.get("/month-comparison", response_model=MonthComparison)
def month_comparison(
    month_a: int = Query(ge=1, le=12),
    year_a: int = Query(ge=2000, le=2200),
    month_b: int = Query(ge=1, le=12),
    year_b: int = Query(ge=2000, le=2200),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Mois A comparé au mois B : revenus, dépenses, épargne et dépenses par catégorie (écart et variation)."""
    return run_async(service.compute_month_comparison(db, month_a, year_a, month_b, year_b))


@router.get("/top-merchants", response_model=TopMerchants)
def top_merchants(
    month: int = Query(ge=1, le=12),
    year: int = Query(ge=2000, le=2200),
    limit: int = Query(default=5, ge=1, le=50),
    account_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return run_async(service.compute_top_merchants(db, month, year, limit, account_id))


@router.get("/account-flow-summary", response_model=AccountFlowSummary)
def account_flow_summary(
    account_id: int = Query(...),
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
    search: str | None = Query(default=None, description="Recherche texte de la liste : dépense moyenne des lignes trouvées"),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Flux net du mois (de paie) courant et du précédent d'un compte + dépense moyenne."""
    return service.compute_account_flow_summary(db, account_id, start_date, end_date, search)


@router.get("/kpi-history", response_model=list[KpiHistoryPoint])
def kpi_history(
    months_count: int = Query(default=6, ge=1, le=24),
    account_id: int | None = Query(default=None),
    db: Session = Depends(get_db)
) -> list[dict[str, Any]]:
    return run_async(service.compute_kpi_history(db, months_count, account_id))


@router.get("/timeseries", response_model=Timeseries)
def timeseries_analytics(
    year: int = Query(ge=2000, le=2200),
    account_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return run_async(service.compute_timeseries(db, year, account_id))


@router.get("/calendar", response_model=Calendar, response_model_exclude_unset=True)
def calendar_analytics(
    month: int = Query(ge=1, le=12),
    year: int = Query(ge=2000, le=2200),
    account_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return run_async(service.compute_calendar(db, month, year, account_id))
