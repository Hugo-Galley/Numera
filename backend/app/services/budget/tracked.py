"""Récurrences suivies par la banque : leur compte est relié, elles sont reconnues (`expected.py`), jamais générées."""
from sqlalchemy.orm import Session

from app.models.recurring_transaction import RecurringTransaction
from app.models.salary_config import SalaryConfig
from app.repositories.budget import expected as repo
from app.repositories.comptes import banking as bank_repo


def tracked_rules(db: Session) -> list[RecurringTransaction]:
    linked = bank_repo.linked_since(db)
    return repo.tracked_rules(db, linked) if linked else []


def is_salary_tracked(db: Session, config: SalaryConfig) -> bool:
    return any(rule.id == config.salary_recurring_id for rule in tracked_rules(db))
