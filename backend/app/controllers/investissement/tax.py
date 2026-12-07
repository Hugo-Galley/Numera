from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.controllers.deps import get_db
from app.core.sync_bridge import run_async
from app.schemas.tax import AnnualReport, TaxOverview, TaxSettings, TaxSettingsUpdate
from app.services.investissement.tax import annual_report, load_tax_settings, save_tax_settings, tax_overview
from app.services.investissement.tax_export import export_csv

router = APIRouter(prefix="/tax", tags=["tax"])


@router.get("/overview", response_model=TaxOverview)
def get_overview(db: Session = Depends(get_db)) -> TaxOverview:
    return run_async(tax_overview(db))


@router.get("/settings", response_model=TaxSettings)
def get_settings(db: Session = Depends(get_db)) -> TaxSettings:
    return load_tax_settings(db)


@router.patch("/settings", response_model=TaxSettings)
def update_settings(payload: TaxSettingsUpdate, db: Session = Depends(get_db)) -> TaxSettings:
    return save_tax_settings(db, payload)


@router.get("/annual-report", response_model=AnnualReport)
def get_annual_report(year: int | None = None, db: Session = Depends(get_db)) -> AnnualReport:
    return run_async(annual_report(db, year))


@router.get(
    "/export",
    responses={200: {"content": {"text/csv": {"schema": {"type": "string"}}}, "description": "Export fiscal CSV de l'année"}},
)
def export_tax_csv(year: int | None = Query(default=None, ge=1900, le=2100), db: Session = Depends(get_db)) -> Response:
    """Export CSV de l'année (revenus, déductions, dividendes, plus-values), à reporter dans la déclaration."""
    resolved, content = run_async(export_csv(db, year))
    return Response(
        content=content.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="numera-fiscal-{resolved}.csv"'},
    )
