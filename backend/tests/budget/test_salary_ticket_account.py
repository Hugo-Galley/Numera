"""Compte des tickets restaurant : jamais déduit du compte du salaire, qui doit rester dans le budget."""
import pytest

from app.models.account import Account
from app.models.salary_config import SalaryConfig
from app.repositories.analytics.common import ticket_restaurant_account_ids

pytestmark = pytest.mark.usefixtures("frozen_clock")

NOVEMBER = {"month": 11, "year": 2026}  # FROZEN_NOW : 16 novembre 2026


@pytest.fixture
def checking(client):
    account_id = client.post("/accounts", json={"name": "Courant", "type": "courant", "currency": "EUR"}).json()["id"]
    for day, type_, amount in (("2026-11-02", "Entree", 3000), ("2026-11-03", "Sortie", 500)):
        response = client.post("/transactions", json={
            "account_id": account_id, "date": f"{day}T00:00:00", "type": type_, "amount": amount, "merchant": "X"})
        assert response.status_code == 201, response.text
    return account_id


def _flows(client):
    budget = client.get("/analytics/budget", params=NOVEMBER).json()
    return budget["revenus_totaux"], budget["depenses_totales"]


def _config(fresh_db):
    with fresh_db() as s:
        return s.query(SalaryConfig).filter(SalaryConfig.is_active.is_(True)).one().ticket_account_id


def test_config_without_ticket_account_keeps_salary_account_in_budget(client, checking, fresh_db):
    """Le formulaire de l'application n'envoie pas de compte tickets : revenus et dépenses tombaient à 0."""
    assert _flows(client) == (3000, 500)

    response = client.post("/salary/config", json={"salary_account_id": checking, "net_salary": 3000})

    assert response.status_code == 200, response.text
    assert response.json()["ticket_account_id"] is None
    assert _config(fresh_db) is None
    assert _flows(client) == (3000, 500)


def test_salary_account_sent_as_ticket_account_is_not_stored(client, checking, fresh_db):
    """Un formulaire ouvert avant la correction renvoie l'ancienne valeur, à la création comme à la modification."""
    same = {"salary_account_id": checking, "ticket_account_id": checking, "net_salary": 3000}
    assert client.post("/salary/config", json=same).status_code == 200
    assert _config(fresh_db) is None

    assert client.put("/salary/config", json={"ticket_account_id": checking}).status_code == 200
    assert _config(fresh_db) is None
    assert _flows(client) == (3000, 500)


def test_moving_the_salary_to_the_ticket_account_clears_the_ticket_account(client, checking, fresh_db):
    other = client.post("/accounts", json={"name": "Swile", "type": "courant", "currency": "EUR"}).json()["id"]
    client.post("/salary/config", json={"salary_account_id": checking, "ticket_account_id": other, "net_salary": 3000})
    assert _config(fresh_db) == other

    assert client.put("/salary/config", json={"salary_account_id": other}).status_code == 200

    assert _config(fresh_db) is None


def test_salary_account_is_never_excluded_from_budget(db_session):
    """Même si la base contient encore l'ancienne valeur, ou si le nom du compte évoque des tickets."""
    salary = Account(name="Courant (ex tickets restaurant)", type="courant", currency="EUR")
    tickets = Account(name="Ticket Restaurant", type="courant", currency="EUR")
    db_session.add_all([salary, tickets])
    db_session.flush()
    db_session.add(SalaryConfig(salary_account_id=salary.id, ticket_account_id=salary.id, net_salary=2000.0))
    db_session.commit()

    assert ticket_restaurant_account_ids(db_session) == {tickets.id}
