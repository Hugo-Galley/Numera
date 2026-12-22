from datetime import date, datetime

import pytest
from sqlalchemy.orm import sessionmaker

from app.core.errors import BusinessRuleError
from app.core.sync_bridge import run_async
from app.models.account import Account
from app.models.salary_config import SalaryConfig
from app.models.salary_month import SalaryMonth
from app.models.telecommuting_day import TelecommutingDay
from app.models.transaction import Transaction
from app.schemas.salary_config import SalaryConfigUpdate, TelecommutingDaysUpdate
from app.services.budget.salary import set_telecommuting_days, update_salary_config
from app.services.budget.salary_generation import check_and_generate_pending_salaries


def _setup(db_session):
    account = Account(name="Courant", type="courant", currency="EUR", active=True)
    db_session.add(account)
    db_session.commit()
    config = SalaryConfig(salary_account_id=account.id, net_salary=1447.0, is_active=True, created_at=datetime(2026, 6, 1))
    db_session.add(config)
    db_session.commit()
    return account, config


def _salaries(db_session, account_id: int) -> list[Transaction]:
    return db_session.query(Transaction).filter(
        Transaction.account_id == account_id, Transaction.merchant == "Salaire"
    ).all()


def test_pending_month_is_generated_on_pay_day(db_session):
    account, config = _setup(db_session)
    db_session.add(SalaryMonth(salary_config_id=config.id, month_label="2026-10", salary_date=date(2026, 10, 27)))
    db_session.commit()

    assert run_async(check_and_generate_pending_salaries(db_session, date(2026, 10, 26))) == 0
    assert run_async(check_and_generate_pending_salaries(db_session, date(2026, 10, 27))) == 1
    assert [t.amount for t in _salaries(db_session, account.id)] == [1447.0]


def test_month_flagged_generated_without_transaction_is_regenerated(db_session):
    # Cas réel : mois marqué généré (génération à l'avance, transaction effacée ensuite)
    account, config = _setup(db_session)
    month = SalaryMonth(
        salary_config_id=config.id, month_label="2026-10", salary_date=date(2026, 10, 27), is_generated=True
    )
    db_session.add(month)
    db_session.commit()

    assert run_async(check_and_generate_pending_salaries(db_session, date(2026, 10, 27))) == 1
    assert len(_salaries(db_session, account.id)) == 1
    db_session.refresh(month)
    assert month.is_generated

    # Passage suivant de la tâche de fond : rien de plus
    assert run_async(check_and_generate_pending_salaries(db_session, date(2026, 10, 27))) == 0
    assert len(_salaries(db_session, account.id)) == 1


def test_manual_salary_entry_prevents_regeneration(db_session):
    account, config = _setup(db_session)
    db_session.add(SalaryMonth(
        salary_config_id=config.id, month_label="2026-10", salary_date=date(2026, 10, 27), is_generated=True
    ))
    db_session.add(Transaction(
        account_id=account.id, date=datetime(2026, 10, 28), month_label="2026-10", type="Entree", merchant="Salaire Axa",
        amount=1420.0, original_amount=1420.0, currency="EUR", running_balance=0.0,
    ))
    db_session.commit()

    assert run_async(check_and_generate_pending_salaries(db_session, date(2026, 10, 28))) == 0
    assert len(db_session.query(Transaction).all()) == 1


def test_old_flagged_month_is_left_alone(db_session):
    account, config = _setup(db_session)
    db_session.add(SalaryMonth(
        salary_config_id=config.id, month_label="2026-07", salary_date=date(2026, 7, 25), is_generated=True
    ))
    db_session.commit()

    assert run_async(check_and_generate_pending_salaries(db_session, date(2026, 10, 27))) == 0
    assert _salaries(db_session, account.id) == []


def test_summary_reports_flag_without_transaction_as_not_generated(client, db_session):
    _, config = _setup(db_session)
    db_session.add(SalaryMonth(
        salary_config_id=config.id, month_label="2026-11", salary_date=date(2026, 11, 25), is_generated=True
    ))
    db_session.commit()

    assert client.get("/salary/summary/2026/11").json()["is_generated"] is False


def _telecommute(db_session, config, month_label: str, days: list[date]) -> None:
    # Écriture directe : simule des jours saisis quand la déduction tenait encore dans le salaire
    db_session.add_all([TelecommutingDay(salary_config_id=config.id, date=d, month_label=month_label) for d in days])
    db_session.commit()


OCTOBER_WORKDAYS = [date(2026, 10, d) for d in range(1, 32) if date(2026, 10, d).weekday() < 5]


def test_salary_is_never_generated_negative(db_session):
    account, config = _setup(db_session)
    config.net_salary, config.ticket_employee_share = 50.0, 4.2  # 22 jours × 4,20 € = 92,40 € > 50 €
    month = SalaryMonth(salary_config_id=config.id, month_label="2026-10", salary_date=date(2026, 10, 27))
    db_session.add(month)
    db_session.commit()
    _telecommute(db_session, config, "2026-10", OCTOBER_WORKDAYS)

    assert run_async(check_and_generate_pending_salaries(db_session, date(2026, 10, 27))) == 0
    assert _salaries(db_session, account.id) == []
    db_session.refresh(month)
    assert not month.is_generated  # régénéré dès que la configuration est corrigée


def test_salary_config_update_refuses_a_deduction_above_a_pending_month_salary(db_session):
    _, config = _setup(db_session)
    db_session.add(SalaryMonth(salary_config_id=config.id, month_label="2026-10", salary_date=date(2026, 10, 27)))
    db_session.commit()
    _telecommute(db_session, config, "2026-10", OCTOBER_WORKDAYS)

    with pytest.raises(BusinessRuleError):
        update_salary_config(db_session, SalaryConfigUpdate(net_salary=50.0))

    db_session.expire_all()
    assert db_session.get(SalaryConfig, config.id).net_salary == 1447.0


def _fresh(db_session, query):
    session = sessionmaker(bind=db_session.get_bind())()
    try:
        return query(session)
    finally:
        session.close()


def _broken_recalculation(monkeypatch, module: str) -> None:
    def broken(db, account_id):
        raise RuntimeError("recalcul interrompu")
    monkeypatch.setattr(f"{module}.recalculate_running_balances", broken)


def test_salary_generation_commits_nothing_when_balance_recalculation_fails(db_session, monkeypatch):
    account, config = _setup(db_session)
    db_session.add(SalaryMonth(salary_config_id=config.id, month_label="2026-10", salary_date=date(2026, 10, 27)))
    db_session.commit()
    _broken_recalculation(monkeypatch, "app.services.budget.salary_generation")

    with pytest.raises(RuntimeError):
        run_async(check_and_generate_pending_salaries(db_session, date(2026, 10, 27)))

    assert _fresh(db_session, lambda s: s.query(Transaction).filter(Transaction.account_id == account.id).count()) == 0
    assert not _fresh(db_session, lambda s: s.query(SalaryMonth).one().is_generated)


def test_telecommuting_change_commits_nothing_when_balance_recalculation_fails(db_session, monkeypatch):
    _, config = _setup(db_session)
    db_session.add(SalaryMonth(salary_config_id=config.id, month_label="2026-10", salary_date=date(2026, 10, 27)))
    db_session.commit()
    assert run_async(check_and_generate_pending_salaries(db_session, date(2026, 10, 27))) == 1
    _broken_recalculation(monkeypatch, "app.services.budget.salary")

    with pytest.raises(RuntimeError):
        run_async(set_telecommuting_days(db_session, 2026, 10, TelecommutingDaysUpdate(dates=OCTOBER_WORKDAYS[:2])))

    amount = _fresh(db_session, lambda s: s.query(Transaction).filter(Transaction.merchant == "Salaire").one().amount)
    assert amount == 1447.0  # montant et solde restent cohérents
