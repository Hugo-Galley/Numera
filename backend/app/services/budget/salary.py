"""Salaire : configuration, mois de paie, télétravail, génération et remise à zéro d'un mois.

Une seule transaction `Entree` « Salaire » par mois = net − jours de télétravail × part salariale du
ticket (aucune transaction TR) ; génération idempotente (`SalaryMonth.is_generated`).
"""
from datetime import date, datetime, time
from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleError, InvalidOperationError, NotFoundError
from app.core.i18n import tr
from app.core.time import today_local
from app.domain.budget_period import civil_bounds
from app.domain.finance import month_label_from_date
from app.domain.salary import converted_salary, month_key, salary_amount, salary_note
from app.models.recurring_transaction import RecurringTransaction
from app.models.salary_config import SalaryConfig
from app.models.salary_month import SalaryMonth
from app.models.telecommuting_day import TelecommutingDay
from app.repositories.budget import salary as repo
from app.schemas.salary_config import (
    SalaryConfigCreate,
    SalaryConfigUpdate,
    SalaryMonthUpdate,
    TelecommutingDaysUpdate,
    WorkTimeRead,
    WorkTimeUpdate,
)
from app.services.budget import reimbursements as remb
from app.services.budget.balances import recalculate_running_balances
from app.services.budget.salary_generation import generate_salary_transactions, is_salary_recorded, pay_day_rate
from app.services.budget.tracked import is_salary_tracked
from app.services.budget.work_time import load_work_time, save_work_time


def _require_config(db: Session) -> SalaryConfig:
    config = repo.active_config(db)
    if not config:
        raise NotFoundError(tr("errors.salary_config_not_found"))
    return config


def sync_recurring_transactions(db: Session, config: SalaryConfig) -> None:
    """Crée ou met à jour la récurrence « Salaire » liée (auto_generate=False : c'est le moteur de
    salaire qui génère, pour éviter les doubles générations) et désactive l'ancienne récurrence TR."""
    rt_salary = repo.get_recurring(db, config.salary_recurring_id) if config.salary_recurring_id else None
    if rt_salary:
        rt_salary.amount = config.net_salary
        rt_salary.account_id = config.salary_account_id
        rt_salary.category_id = config.salary_category_id
        rt_salary.auto_generate = False
    else:
        rt_salary = RecurringTransaction(
            account_id=config.salary_account_id,
            name="Salaire",
            type="Entree",
            amount=config.net_salary,
            currency="EUR",
            category_id=config.salary_category_id,
            frequency="monthly",
            day_of_month=25,
            start_date=datetime.combine(today_local().replace(day=25), time.min),
            auto_generate=False,
        )
        db.add(rt_salary)
        db.flush()
        config.salary_recurring_id = rt_salary.id
    if config.ticket_recurring_id:
        repo.disable_recurring(db, config.ticket_recurring_id)


def _separate_ticket_account(config: SalaryConfig) -> None:
    """Le compte tickets sort de tout le budget : ce n'est donc jamais le compte du salaire (aucun compte dédié → None)."""
    if config.ticket_account_id == config.salary_account_id:
        config.ticket_account_id = None


def get_salary_config(db: Session) -> SalaryConfig:
    return _require_config(db)


def create_salary_config(db: Session, config_in: SalaryConfigCreate) -> SalaryConfig:
    # Désactive l'ancienne configuration ET ses récurrences
    for old in repo.active_configs(db):
        old.is_active = False
        for recurring_id in (old.salary_recurring_id, old.ticket_recurring_id):
            if recurring_id:
                repo.disable_recurring(db, recurring_id)
    config = SalaryConfig(**config_in.model_dump())
    _separate_ticket_account(config)
    db.add(config)
    db.flush()
    sync_recurring_transactions(db, config)
    db.commit()
    db.refresh(config)
    return config


def update_salary_config(db: Session, config_in: SalaryConfigUpdate) -> SalaryConfig:
    config = _require_config(db)
    changes = config_in.model_dump(exclude_unset=True)
    net_salary = changes.get("net_salary") or config.net_salary
    share = changes.get("ticket_employee_share") or config.ticket_employee_share
    # Un mois à venir déjà saisi garderait sinon une déduction supérieure au salaire (Entree négative)
    if salary_amount(net_salary, repo.max_pending_telecommuting_days(db, config.id), share) <= 0:
        raise BusinessRuleError(tr("errors.salary_deduction_exceeds"))
    for field, value in changes.items():
        setattr(config, field, value)
    _separate_ticket_account(config)
    sync_recurring_transactions(db, config)
    db.commit()
    db.refresh(config)
    return config


def get_work_time(db: Session) -> WorkTimeRead:
    return load_work_time(db)


def update_work_time(db: Session, update: WorkTimeUpdate) -> WorkTimeRead:
    return save_work_time(db, update)


def get_salary_months(db: Session, year: int) -> list[SalaryMonth]:
    config = repo.active_config(db)
    return repo.months_of_year(db, config.id, year) if config else []


def set_salary_month_date(db: Session, year: int, month: int, data: SalaryMonthUpdate) -> SalaryMonth:
    config = _require_config(db)
    month_label = month_key(year, month)
    record = repo.month_record(db, config.id, month_label)
    if record:
        if data.salary_date is not None:
            record.salary_date = data.salary_date
        if data.ticket_date is not None:
            record.ticket_date = data.ticket_date
    else:
        if data.salary_date is None:
            raise InvalidOperationError(tr("errors.salary_date_required"))
        record = SalaryMonth(salary_config_id=config.id, month_label=month_label,
                             salary_date=data.salary_date, ticket_date=data.ticket_date)
        db.add(record)
    db.commit()
    db.refresh(record)
    return record


def get_telecommuting_days(db: Session, year: int, month: int) -> list[TelecommutingDay]:
    config = repo.active_config(db)
    return repo.telecommuting_days(db, config.id, month_key(year, month)) if config else []


def _validated_dates(config: SalaryConfig, year: int, month: int, dates: list[date]) -> list[date]:
    """Tout est validé avant d'effacer l'existant : un refus ne doit rien modifier."""
    month_label = month_key(year, month)
    dates = sorted(set(dates))  # un jour en double ne compte qu'une fois
    for d in dates:
        if (d.year, d.month) != (year, month):
            raise BusinessRuleError(tr("errors.date_outside_month", date=d, month=month_label))
        if d.weekday() >= 5:
            raise InvalidOperationError(tr("errors.date_weekend", date=d))
    if salary_amount(config.net_salary, len(dates), config.ticket_employee_share) <= 0:
        raise BusinessRuleError(tr("errors.salary_deduction_exceeds"))
    return dates


async def set_telecommuting_days(db: Session, year: int, month: int, data: TelecommutingDaysUpdate) -> dict[str, Any]:
    config = _require_config(db)
    month_label = month_key(year, month)
    dates = _validated_dates(config, year, month, data.dates)
    repo.replace_telecommuting_days(db, config.id, month_label, dates)

    # Mois déjà généré : la transaction « Salaire » suit le nouveau nombre de jours
    month_record = repo.month_record(db, config.id, month_label)
    tx_salary = None
    if month_record and month_record.is_generated:
        real_salary = salary_amount(config.net_salary, len(dates), config.ticket_employee_share)
        tx_salary = repo.salary_transaction(db, config.salary_recurring_id, month_label)
        if tx_salary:
            rate = await pay_day_rate(db, tx_salary.account_id, tx_salary.date.date())
            amount = converted_salary(real_salary, rate)
            remb.check_transaction_change(db, tx_salary, tx_salary.type, amount)
            tx_salary.amount = amount
            tx_salary.original_amount = real_salary
            tx_salary.currency = "EUR"
            tx_salary.note = salary_note(config.net_salary, len(dates), config.ticket_employee_share, real_salary)
    db.flush()  # autoflush désactivé : le recalcul doit voir le nouveau montant
    if tx_salary:
        recalculate_running_balances(db, tx_salary.account_id)
    db.commit()  # un seul commit, après le recalcul
    return {"status": "ok"}


def _received(db: Session, config: SalaryConfig, year: int, month: int) -> float | None:
    if not config.salary_recurring_id:
        return None
    return repo.received_salary(db, config.salary_recurring_id, *civil_bounds(year, month))


def get_month_summary(db: Session, year: int, month: int) -> dict[str, Any]:
    config = _require_config(db)
    month_label = month_key(year, month)
    month_record = repo.month_record(db, config.id, month_label)
    tt_days = repo.count_telecommuting_days(db, config.id, month_label)
    return {
        "month_label": month_label,
        "from_bank": is_salary_tracked(db, config),
        "received_amount": _received(db, config, year, month),
        "salary_date": month_record.salary_date if month_record else None,
        "ticket_date": month_record.ticket_date if month_record else None,
        "net_salary": config.net_salary,
        "tt_days_count": tt_days,
        "ticket_deduction": tt_days * config.ticket_employee_share,
        "real_salary": salary_amount(config.net_salary, tt_days, config.ticket_employee_share),
        "ticket_credit": tt_days * config.ticket_value,
        # Un drapeau sans transaction derrière ne compte pas : le mois redevient générable
        "is_generated": bool(month_record and month_record.is_generated and is_salary_recorded(db, config, month_record)),
    }


async def trigger_generation(db: Session, year: int, month: int) -> dict[str, Any]:
    """Génère à la main la transaction de salaire d'un mois."""
    config = _require_config(db)
    if is_salary_tracked(db, config):
        raise InvalidOperationError(tr("errors.salary_from_bank"))
    month_label = month_key(year, month)
    month_record = repo.month_record(db, config.id, month_label)
    if not month_record:
        raise InvalidOperationError(tr("errors.salary_date_not_configured"))
    if month_record.is_generated and is_salary_recorded(db, config, month_record):
        raise InvalidOperationError(tr("errors.salary_already_generated"))
    # Saisie à l'avance : rien n'est créé avant la date de paie, la tâche de fond
    # (check_and_generate_pending_salaries) enregistre la transaction ce jour-là.
    if month_record.salary_date > today_local():
        return {"status": "scheduled", "salary_date": month_record.salary_date.isoformat()}
    if not await generate_salary_transactions(db, config, month_record, month_label):
        raise InvalidOperationError(tr("errors.salary_generation_failed"))
    return {"status": "ok"}


def reset_generation(db: Session, year: int, month: int) -> dict[str, Any]:
    """Remet un mois à « non généré » et supprime sa transaction de salaire (libellé ISO ou ancien
    libellé français, récurrente ou orpheline). Les remboursements affectés sont resynchronisés."""
    config = _require_config(db)
    month_label = month_key(year, month)
    labels = [month_label, month_label_from_date(datetime(year, month, 1))]
    month_record = repo.month_record(db, config.id, month_label)
    if not month_record:
        raise InvalidOperationError(tr("errors.salary_month_not_found"))
    month_record.is_generated = False

    recurring_ids = [i for i in (config.salary_recurring_id, config.ticket_recurring_id) if i]
    doomed = repo.salary_transactions_for(db, labels, recurring_ids)
    doomed_accounts = {t.account_id for t in doomed}  # pas ceux de la configuration : elle a pu changer depuis
    reimbursement_others: set[int] = set()
    for doomed_tx in doomed:
        reimbursement_others |= remb.detach_before_delete(db, doomed_tx)
    reimbursement_others -= {t.id for t in doomed}
    db.flush()
    repo.delete_salary_transactions(db, labels, recurring_ids)
    remb.sync_offsets(db, reimbursement_others)
    db.flush()
    for account_id in doomed_accounts:
        recalculate_running_balances(db, account_id)
    db.commit()  # un seul commit, après le recalcul
    return {"status": "ok"}
