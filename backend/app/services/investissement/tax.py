"""Page Fiscalité : réglages, aperçu des enveloppes, récap annuel du CTO."""
from datetime import date, datetime, time

from sqlalchemy.orm import Session

from app.core.i18n import tr
from app.core.logging import get_logger
from app.core.time import end_of_today, today_local
from app.db.system_settings import get_setting, set_setting
from app.domain.tax import (
    PeeLot,
    allocation_advice,
    av_status,
    guess_tax_wrapper,
    ldds_status,
    lep_status,
    livret_a_status,
    livret_jeune_status,
    next_key_date,
    pea_status,
    pee_status,
    per_status,
)
from app.models.account import Account
from app.repositories.investissement import tax as repo
from app.schemas.tax import (
    AllocationAdvice,
    AnnualReport,
    CtoYearRow,
    KeyDate,
    TaxOverview,
    TaxSettings,
    TaxSettingsUpdate,
    WrapperCard,
    WrapperSuggestion,
)
from app.services.analytics.budget import compute_resilience
from app.services.budget.budget_period import current_period
from app.services.comptes.wealth import account_values
from app.services.investissement.dividends import load_dividends_eur
from app.services.investissement.holdings.replay import replay_account
from app.services.investissement.tax_figures import current_rules, describe_rules

logger = get_logger(__name__)

SETTING_KEYS = {
    "tmi_pct": "tax_tmi_pct",
    "prior_year_pro_income": "tax_prior_year_pro_income",
    "household": "tax_household",
    "gross_annual_salary": "tax_gross_annual_salary",
}


def load_tax_settings(db: Session) -> TaxSettings:
    defaults = TaxSettings()
    return TaxSettings(
        tmi_pct=float(get_setting(db, SETTING_KEYS["tmi_pct"], defaults.tmi_pct)),
        prior_year_pro_income=float(get_setting(db, SETTING_KEYS["prior_year_pro_income"], defaults.prior_year_pro_income)),
        household=get_setting(db, SETTING_KEYS["household"], defaults.household),
        gross_annual_salary=float(get_setting(db, SETTING_KEYS["gross_annual_salary"], defaults.gross_annual_salary)),
    )


def save_tax_settings(db: Session, update: TaxSettingsUpdate) -> TaxSettings:
    for field, value in update.model_dump(exclude_unset=True).items():
        if value is not None:
            set_setting(db, SETTING_KEYS[field], str(value))
    db.commit()
    return load_tax_settings(db)


def _partial_history_alert(db: Session, account: Account) -> str | None:
    """Un inventaire ou relevé de départ résume l'historique antérieur : les versements d'avant ne sont pas saisis."""
    has_zero_point = repo.has_zero_point_snapshot(db, account.id)
    if account.holdings_baseline_date is not None or has_zero_point:
        return tr("tax.partial_history")
    return None


async def build_overview(db: Session, today: date, precaution_months: float | None = None) -> TaxOverview:
    """Cartes par enveloppe + ordre de remplissage conseillé (`precaution_months` = mois de dépenses couverts)."""
    rules = current_rules(db, today.year)
    settings = load_tax_settings(db)
    before = end_of_today()  # règle 12 : un versement à venir n'entame aucun plafond
    accounts = repo.wrapped_accounts(db)
    values = await account_values(db, accounts)
    cards: list[WrapperCard] = []
    per_accounts = [a for a in accounts if a.tax_wrapper == "per"]
    for account in accounts:
        kind = account.tax_wrapper
        name = account.name
        if kind == "pea":
            versements = sum(t.amount for t in repo.contributions(db, account.id, "versement", before))
            withdrawals = [t.date.date() for t in repo.contributions(db, account.id, "retrait", before)]
            status = pea_status(versements, account.opened_at, withdrawals, today, rules)
            partial = _partial_history_alert(db, account)
            if partial:
                status["alerts"].append(partial)
        elif kind == "per":
            if account is not per_accounts[0]:
                continue  # le plafond de déduction est celui du foyer : une seule carte pour tous les PER
            versements = sum(
                t.amount for a in per_accounts for t in repo.contributions(db, a.id, "versement", before, year=today.year)
            )
            status = per_status(versements, settings.prior_year_pro_income, settings.tmi_pct, rules)
            name = " + ".join(a.name for a in per_accounts)
        elif kind == "livret_a":
            status = livret_a_status(values[account.id].value, rules)
        elif kind == "livret_jeune":
            status = livret_jeune_status(values[account.id].value, rules)
        elif kind == "ldds":
            status = ldds_status(values[account.id].value, rules)
        elif kind == "lep":
            status = lep_status(values[account.id].value, rules)
        elif kind == "pee":
            lots = [
                PeeLot(t.date.date(), t.amount, "abondement" in (t.note or "").lower())
                for t in repo.contributions(db, account.id, "versement", before)
            ]
            withdrawn = sum(t.amount for t in repo.contributions(db, account.id, "retrait", before))
            status = pee_status(lots, withdrawn, settings.gross_annual_salary, today, rules)
        elif kind == "assurance_vie":
            status = av_status(account.opened_at, settings.household, today, rules)
        else:  # cto : pas de plafond, seul le récap annuel compte
            status = {}
        cards.append(
            WrapperCard(
                kind=kind,
                account_id=account.id,
                account_name=name,
                opened_at=account.opened_at.isoformat() if account.opened_at else None,
                **status,
            )
        )
    suggestions = [
        WrapperSuggestion(account_id=a.id, account_name=a.name, kind=kind)
        for a in repo.unwrapped_accounts(db)
        if (kind := guess_tax_wrapper(a.name, a.type))
    ]
    rows = [card.model_dump() for card in cards]
    advice = allocation_advice(rows, precaution_months, settings.tmi_pct)
    key_date = next_key_date(rows, today)
    return TaxOverview(
        year=today.year, settings=settings, wrappers=cards, suggestions=suggestions,
        allocation_advice=[AllocationAdvice(**step) for step in advice], precaution_months=precaution_months,
        next_key_date=KeyDate(**key_date) if key_date else None, rules=describe_rules(db, today.year),
    )


async def annual_report(db: Session, year: int | None) -> AnnualReport:
    """Rapport fiscal de l'année demandée (année en cours par défaut)."""
    return await build_annual_report(db, year or today_local().year)


async def tax_overview(db: Session, today: date | None = None) -> TaxOverview:
    """Vue fiscale du jour ; sans épargne de précaution calculable, le conseil reste donné (`precaution_months` None)."""
    today = today or today_local()
    try:
        months = (await compute_resilience(db, *current_period(db, datetime.combine(today, time.min))))["months"]
    except Exception as exc:  # le conseil reste utile sans l'épargne de précaution
        logger.warning(f"Resilience unavailable for tax advice: {exc}")
        months = None
    return await build_overview(db, today, months)


async def build_annual_report(db: Session, year: int) -> AnnualReport:
    """Dividendes (2DC) et plus-values réalisées (3VG gain, 3VH perte) des comptes CTO pour l'année."""
    rules = current_rules(db, year)
    accounts = repo.cto_accounts(db)
    rows: list[CtoYearRow] = []
    warnings: list[str] = []
    for account in accounts:
        # Rejeu des opérations seul : aucun cours ni taux de change n'est demandé au réseau (GET sans effet de bord)
        sales = [sale for sale in (await replay_account(db, account.id)).realized if sale.date.year == year]
        unknown = sum(1 for sale in sales if sale.realized_eur is None)
        known = [sale for sale in sales if sale.realized_eur is not None]
        dividends = [d for d in await load_dividends_eur(db, account.id) if d.tx.date.year == year]
        estimated = sorted({sale.ticker for sale in known if sale.cost_eur_estimated})
        if estimated:
            warnings.append(tr("tax.report.fx_estimated", account=account.name, tickers=", ".join(estimated)))
        if unknown:
            warnings.append(tr("tax.report.unknown_cost", account=account.name, count=unknown))
        rows.append(
            CtoYearRow(
                account_id=account.id,
                account_name=account.name,
                dividends_gross_eur=round(sum(d.gross_eur for d in dividends), 2),
                dividends_net_eur=round(sum(d.net_eur for d in dividends), 2),
                withholding_eur=round(sum(d.tax_eur for d in dividends), 2),
                realized_eur=round(sum(sale.realized_eur or 0.0 for sale in known), 2),
                proceeds_eur=round(sum(sale.proceeds_eur or 0.0 for sale in known), 2),
                sales=len(sales),
                unknown_cost_sales=unknown,
            )
        )
    dividends_gross = sum(r.dividends_gross_eur for r in rows)
    realized_total = sum(r.realized_eur for r in rows)
    gains, losses = max(realized_total, 0.0), max(-realized_total, 0.0)
    return AnnualReport(
        year=year,
        pfu_rate_dividends=rules.pfu_rate_dividends,
        pfu_rate_gains=rules.pfu_rate_gains,
        accounts=rows,
        box_2dc=round(dividends_gross, 2),
        box_3vg=round(gains, 2),
        box_3vh=round(losses, 2),
        estimated_pfu_eur=round(dividends_gross * rules.pfu_rate_dividends + gains * rules.pfu_rate_gains, 2),
        warnings=warnings,
    )
