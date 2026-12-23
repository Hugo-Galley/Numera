"""Export fiscal d'une année : revenus, déductions, dividendes et plus-values, prêt à reporter dans la déclaration."""
from collections import defaultdict
from datetime import date

from sqlalchemy.orm import Session

from app.core.i18n import tr
from app.core.time import end_of_today, today_local
from app.domain.currency import to_eur
from app.domain.tax_export import DAYS, EUR, ExportRow, render_csv
from app.integrations.currency import get_exchange_rates
from app.repositories.budget.salary import count_telecommuting_days_between
from app.repositories.investissement import tax as repo
from app.schemas.tax import AnnualReport
from app.services.investissement.tax import build_annual_report


def _income_rows(db: Session, year: int, rates: dict[str, float]) -> list[ExportRow]:
    """Revenus en EUR (mêmes taux que le budget), par catégorie décroissante puis au total."""
    section = tr("tax.export.income")
    by_category: dict[str, float] = defaultdict(float)
    for name, currency, total in repo.income_by_category(db, year, before=end_of_today()):
        by_category[name or tr("tax.export.uncategorized")] += to_eur(total, currency, rates)
    income = sorted(by_category.items(), key=lambda item: item[1], reverse=True)
    rows = [ExportRow(section, name, total) for name, total in income]
    rows.append(ExportRow(section, tr("tax.export.total_income"), sum(total for _, total in income)))
    return rows


def _deduction_rows(db: Session, year: int) -> list[ExportRow]:
    per_accounts = [a for a in repo.wrapped_accounts(db) if a.tax_wrapper == "per"]
    per_total = sum(t.amount for a in per_accounts for t in repo.contributions(db, a.id, "versement", end_of_today(), year=year))
    telework = count_telecommuting_days_between(db, date(year, 1, 1), min(date(year + 1, 1, 1), end_of_today().date()))
    section = tr("tax.export.deductions")
    return [
        ExportRow(section, tr("tax.export.per"), per_total, box="6NS"),
        ExportRow(section, tr("tax.export.telework"), telework, unit=DAYS),
    ]


def _capital_rows(report: AnnualReport) -> list[ExportRow]:
    dividends, gains = tr("tax.export.dividends"), tr("tax.export.gains")
    rows = [ExportRow(dividends, tr("tax.export.div_account", account=r.account_name), r.dividends_gross_eur) for r in report.accounts]
    rows.append(ExportRow(dividends, tr("tax.export.div_total"), report.box_2dc, box="2DC"))
    rows.append(ExportRow(dividends, tr("tax.export.withholding"), sum(r.withholding_eur for r in report.accounts)))
    for r in report.accounts:
        key = "tax.export.gain_account" if r.realized_eur >= 0 else "tax.export.loss_account"
        rows.append(ExportRow(gains, tr(key, account=r.account_name), abs(r.realized_eur)))
    rows.append(ExportRow(gains, tr("tax.export.gain_total"), report.box_3vg, box="3VG"))
    rows.append(ExportRow(gains, tr("tax.export.loss_total"), report.box_3vh, box="3VH"))
    return rows


async def build_export_rows(db: Session, year: int) -> list[ExportRow]:
    report = await build_annual_report(db, year)
    rows = _income_rows(db, year, await get_exchange_rates("EUR")) + _deduction_rows(db, year) + _capital_rows(report)
    rows.extend(ExportRow(tr("tax.export.warnings"), warning, None) for warning in report.warnings)
    return rows


async def export_csv(db: Session, year: int | None) -> tuple[int, str]:
    """(année, contenu CSV) ; année en cours par défaut."""
    year = year or today_local().year
    rows = await build_export_rows(db, year)
    return year, render_csv(rows, tr("tax.export.header").split(";"), {EUR: "EUR", DAYS: tr("tax.export.unit_days")})
