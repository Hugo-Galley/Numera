"""Salaire : compte en devise (taux de la date de paie), génération simultanée et remise à zéro en un seul commit."""
import contextlib
import threading
from datetime import date, datetime

import pytest

from app.core.sync_bridge import run_async
from app.models.account import Account
from app.models.exchange_rate import HistoricalExchangeRate
from app.models.recurring_transaction import RecurringTransaction
from app.models.salary_config import SalaryConfig
from app.models.salary_month import SalaryMonth
from app.models.transaction import Transaction
from app.repositories.budget import salary as salary_repo
from app.services.budget import salary as salary_service
from app.services.budget.salary_generation import check_and_generate_pending_salaries

pytestmark = pytest.mark.usefixtures("frozen_clock")

PAY_DAY = date(2026, 10, 27)


def _setup(db_session, currency: str = "EUR", net: float = 3000.0) -> tuple[Account, SalaryConfig]:
    account = Account(name="Courant", type="courant", currency=currency)
    db_session.add(account)
    db_session.flush()
    config = SalaryConfig(salary_account_id=account.id, net_salary=net, ticket_employee_share=4.0, created_at=datetime(2026, 6, 1))
    db_session.add(config)
    db_session.flush()
    db_session.add(SalaryMonth(salary_config_id=config.id, month_label="2026-10", salary_date=PAY_DAY))
    db_session.commit()
    return account, config


def _salaries(fresh_db) -> list[Transaction]:
    with fresh_db() as s:
        return s.query(Transaction).filter(Transaction.merchant == "Salaire").all()


def test_salary_on_a_foreign_account_is_converted_at_the_pay_day_rate(client, db_session, fresh_db):
    """Net de 3000 € : 3600 $ au taux du 27 octobre (1,20), jamais 3000 $ étiquetés EUR."""
    _setup(db_session, "USD")
    db_session.add(HistoricalExchangeRate(date=PAY_DAY, currency="USD", rate=1.2))
    db_session.commit()

    assert client.post("/salary/generate/2026/10").status_code == 200
    [salary] = _salaries(fresh_db)
    assert (salary.amount, salary.original_amount, salary.currency, salary.running_balance) == (3600, 3000, "EUR", 3600)

    # Deux jours de télétravail saisis après coup : 2992 €, au même taux
    assert client.put("/salary/telecommuting/2026/10", json={"dates": ["2026-10-01", "2026-10-02"]}).status_code == 200
    [salary] = _salaries(fresh_db)
    assert (salary.amount, salary.original_amount, salary.currency, salary.running_balance) == (3590.4, 2992, "EUR", 3590.4)


def test_salary_without_any_rate_is_refused_and_stays_pending(client, db_session, fresh_db):
    _setup(db_session, "SEK")

    assert client.post("/salary/generate/2026/10").status_code == 422

    assert _salaries(fresh_db) == []
    with fresh_db() as s:
        assert s.query(SalaryMonth).one().is_generated is False


def test_simultaneous_generations_create_one_salary(db_session, fresh_db, monkeypatch):
    """Bouton « Générer » pendant la tâche de fond : les deux lisent « non généré » avant que l'une écrive."""
    _setup(db_session)
    together = threading.Barrier(2)
    count = salary_repo.count_telecommuting_days

    def both_reach_this_point(db, config_id, label):
        with contextlib.suppress(threading.BrokenBarrierError):  # rompue : l'autre attend le verrou, c'est voulu
            together.wait(timeout=1)
        return count(db, config_id, label)

    monkeypatch.setattr(salary_repo, "count_telecommuting_days", both_reach_this_point)
    generated: list[int] = []

    def run() -> None:
        with fresh_db() as session:
            generated.append(run_async(check_and_generate_pending_salaries(session, PAY_DAY)))

    threads = [threading.Thread(target=run) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)

    assert len(_salaries(fresh_db)) == 1
    assert sorted(generated) == [0, 1]


def test_reset_commits_nothing_when_balance_recalculation_fails(client, db_session, fresh_db, monkeypatch):
    _setup(db_session)
    assert client.post("/salary/generate/2026/10").status_code == 200

    def broken(db, account_id):
        raise RuntimeError("recalcul interrompu")

    monkeypatch.setattr(salary_service, "recalculate_running_balances", broken)
    with pytest.raises(RuntimeError):
        salary_service.reset_generation(db_session, 2026, 10)
    db_session.rollback()

    assert len(_salaries(fresh_db)) == 1
    with fresh_db() as s:
        assert s.query(SalaryMonth).one().is_generated is True


def test_reset_recalculates_the_account_that_held_the_salary(client, db_session, fresh_db):
    """Compte de salaire changé depuis la génération : c'est l'ancien compte qui perd la ligne."""
    old = client.post("/accounts", json={"name": "Ancien", "type": "courant", "currency": "EUR"}).json()["id"]
    new = client.post("/accounts", json={"name": "Nouveau", "type": "courant", "currency": "EUR"}).json()["id"]
    client.post("/salary/config", json={"salary_account_id": old, "net_salary": 3000})
    client.put("/salary/months/2026/10", json={"salary_date": "2026-10-27"})
    assert client.post("/salary/generate/2026/10").status_code == 200
    later = client.post("/transactions", json={"account_id": old, "date": "2026-10-30T00:00:00", "type": "Entree", "amount": 10,
                                               "merchant": "X"}).json()["id"]
    client.put("/salary/config", json={"salary_account_id": new})

    assert client.delete("/salary/generate/2026/10").status_code == 200

    with fresh_db() as s:
        assert s.get(Transaction, later).running_balance == 10


def test_salary_recurrence_starts_in_the_local_month(client, db_session, frozen_clock, monkeypatch):
    """1er décembre à 0 h 30 heure locale = 30 novembre 23 h 30 UTC : la récurrence part de décembre."""
    monkeypatch.setattr(salary_service, "today_local", lambda: date(2026, 12, 1))
    frozen_clock.move_to(datetime(2026, 11, 30, 23, 30))
    account_id = client.post("/accounts", json={"name": "Courant", "type": "courant", "currency": "EUR"}).json()["id"]

    client.post("/salary/config", json={"salary_account_id": account_id, "net_salary": 3000})

    assert db_session.query(RecurringTransaction).one().start_date == datetime(2026, 12, 25)
