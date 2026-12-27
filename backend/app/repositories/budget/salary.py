from datetime import date, datetime

from sqlalchemy import ColumnElement, and_, func, or_
from sqlalchemy.orm import Query, Session

from app.models.account import Account
from app.models.category import Category
from app.models.recurring_transaction import RecurringTransaction
from app.models.salary_config import SalaryConfig
from app.models.salary_month import SalaryMonth
from app.models.telecommuting_day import TelecommutingDay
from app.models.transaction import Transaction

SALARY_MERCHANTS = ["Salaire", "Tickets Restaurant"]


def _generated() -> ColumnElement[bool]:
    """Ligne créée par Numera : une opération reçue de la banque ou d'un relevé n'est ni réécrite ni supprimée."""
    return and_(Transaction.external_ref.is_(None), Transaction.import_key.is_(None), Transaction.bank_merge.is_(None))


def active_config(db: Session) -> SalaryConfig | None:
    return db.query(SalaryConfig).filter(SalaryConfig.is_active == True).first()


def active_configs(db: Session) -> list[SalaryConfig]:
    return db.query(SalaryConfig).filter(SalaryConfig.is_active == True).all()


def get_recurring(db: Session, recurring_id: int) -> RecurringTransaction | None:
    return db.query(RecurringTransaction).filter_by(id=recurring_id).first()


def disable_recurring(db: Session, recurring_id: int) -> None:
    db.query(RecurringTransaction).filter_by(id=recurring_id).update({"is_active": False, "auto_generate": False})


def account_currency(db: Session, account_id: int) -> str:
    return db.query(Account.currency).filter(Account.id == account_id).scalar() or "EUR"


def lock_month(db: Session, month_id: int) -> None:
    """Prend le verrou d'écriture sur le mois (mise à jour neutre), rendu au commit : une génération à la fois."""
    db.query(SalaryMonth).filter(SalaryMonth.id == month_id).update(
        {SalaryMonth.is_generated: SalaryMonth.is_generated}, synchronize_session=False)


def months_of_year(db: Session, config_id: int, year: int) -> list[SalaryMonth]:
    return db.query(SalaryMonth).filter(
        SalaryMonth.salary_config_id == config_id,
        SalaryMonth.month_label.startswith(f"{year}-"),
    ).all()


def month_record(db: Session, config_id: int, month_label: str) -> SalaryMonth | None:
    return db.query(SalaryMonth).filter(
        SalaryMonth.salary_config_id == config_id,
        SalaryMonth.month_label == month_label,
    ).first()


def _telecommuting(db: Session, config_id: int, month_label: str) -> Query[TelecommutingDay]:
    return db.query(TelecommutingDay).filter(
        TelecommutingDay.salary_config_id == config_id,
        TelecommutingDay.month_label == month_label,
    )


def telecommuting_days(db: Session, config_id: int, month_label: str) -> list[TelecommutingDay]:
    return _telecommuting(db, config_id, month_label).all()


def count_telecommuting_days(db: Session, config_id: int, month_label: str) -> int:
    return _telecommuting(db, config_id, month_label).count()


def max_pending_telecommuting_days(db: Session, config_id: int) -> int:
    """Plus grand nombre de jours de télétravail d'un mois dont le salaire n'est pas encore généré."""
    generated = db.query(SalaryMonth.month_label).filter(
        SalaryMonth.salary_config_id == config_id, SalaryMonth.is_generated.is_(True)
    )
    counts = (
        db.query(func.count(TelecommutingDay.id))
        .filter(TelecommutingDay.salary_config_id == config_id, TelecommutingDay.month_label.not_in(generated))
        .group_by(TelecommutingDay.month_label)
        .all()
    )
    return max((count for (count,) in counts), default=0)


def replace_telecommuting_days(db: Session, config_id: int, month_label: str, dates: list[date]) -> None:
    _telecommuting(db, config_id, month_label).delete()
    db.add_all([TelecommutingDay(salary_config_id=config_id, date=d, month_label=month_label) for d in dates])


def salary_transaction(db: Session, salary_recurring_id: int | None, month_label: str) -> Transaction | None:
    return db.query(Transaction).filter(
        Transaction.recurring_transaction_id == salary_recurring_id,
        Transaction.month_label == month_label,
        _generated(),
    ).first()


def _orphan_salary_filter(labels: list[str]) -> ColumnElement[bool]:
    """Anciennes transactions de salaire ou de tickets sans récurrence."""
    return and_(
        Transaction.merchant.in_(SALARY_MERCHANTS),
        Transaction.month_label.in_(labels),
        Transaction.is_recurring == True,
        Transaction.recurring_transaction_id == None,
    )


def salary_transactions_for(db: Session, labels: list[str], recurring_ids: list[int]) -> list[Transaction]:
    """Transactions de salaire d'un mois (libellé ISO ou ancien libellé français), récurrentes ou orphelines."""
    return db.query(Transaction).filter(
        Transaction.month_label.in_(labels),
        _generated(),
        or_(Transaction.recurring_transaction_id.in_(recurring_ids), _orphan_salary_filter(labels)),
    ).all()


def delete_salary_transactions(db: Session, labels: list[str], recurring_ids: list[int]) -> None:
    for recurring_id in recurring_ids:
        db.query(Transaction).filter(
            Transaction.recurring_transaction_id == recurring_id,
            Transaction.month_label.in_(labels),
            _generated(),
        ).delete(synchronize_session="fetch")
    db.query(Transaction).filter(_orphan_salary_filter(labels)).delete(synchronize_session="fetch")


def transaction_of_recurring_on(db: Session, recurring_id: int, when: date) -> Transaction | None:
    return db.query(Transaction).filter(
        Transaction.recurring_transaction_id == recurring_id, Transaction.date == when
    ).first()


def received_salary(db: Session, recurring_id: int, start: datetime, end: datetime) -> float | None:
    """Total reçu de la banque et reconnu comme salaire dans [start, end[ ; None si rien."""
    total = db.query(func.sum(Transaction.amount)).filter(
        Transaction.recurring_transaction_id == recurring_id, Transaction.date >= start, Transaction.date < end,
        ~_generated()).scalar()
    return None if total is None else round(float(total), 2)


def latest_month(db: Session, config_id: int) -> SalaryMonth | None:
    return (
        db.query(SalaryMonth)
        .filter(SalaryMonth.salary_config_id == config_id)
        .order_by(SalaryMonth.salary_date.desc())
        .first()
    )


def month_labels(db: Session, config_id: int) -> set[str]:
    return {
        label for (label,) in db.query(SalaryMonth.month_label).filter(SalaryMonth.salary_config_id == config_id).all()
    }


def has_salary_entry(db: Session, account_id: int, category_id: int | None, start: datetime, end: datetime,
                     recurring_id: int | None = None) -> bool:
    """Une entrée de salaire (libellé « salaire… » ou catégorie de rôle `salaire`) existe sur le compte entre `start` et `end` exclu."""
    salary_like: list[ColumnElement[bool]] = [Transaction.merchant.ilike("salaire%"), Category.role == "salaire"]
    if category_id:
        salary_like.append(Transaction.category_id == category_id)
    if recurring_id:
        salary_like.append(Transaction.recurring_transaction_id == recurring_id)
    return db.query(Transaction.id).outerjoin(Category, Category.id == Transaction.category_id).filter(
        Transaction.account_id == account_id,
        Transaction.type == "Entree",
        Transaction.date >= start,
        Transaction.date < end,
        or_(*salary_like),
    ).first() is not None


def pending_months(db: Session, config_id: int, recent_since: date, until: date) -> list[SalaryMonth]:
    """Mois non générés, ou dont la date de paie est récente, jusqu'à `until` inclus."""
    return db.query(SalaryMonth).filter(
        SalaryMonth.salary_config_id == config_id,
        or_(SalaryMonth.is_generated == False, SalaryMonth.salary_date >= recent_since),
        SalaryMonth.salary_date <= until,
    ).all()


def count_telecommuting_days_between(db: Session, start: date, end: date) -> int:
    """Jours de télétravail déclarés sur [start, end[ (toutes configurations)."""
    return db.query(TelecommutingDay).filter(TelecommutingDay.date >= start, TelecommutingDay.date < end).count()
