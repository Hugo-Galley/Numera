"""Objectif lié à un compte : il suit la valeur du compte, relevés et positions compris."""
import pytest

pytestmark = pytest.mark.usefixtures("frozen_clock")  # 16 novembre 2026


def _account(client, type_="assurance_vie", currency="EUR", **extra):
    return client.post("/accounts", json={"name": type_, "type": type_, "currency": currency, **extra}).json()["id"]


def _statement(client, account_id, date, value):
    resp = client.post("/balance-snapshots", json={"account_id": account_id, "date": f"{date}T00:00:00", "current_value": value})
    assert resp.status_code in (200, 201), resp.text


def _tx(client, account_id, date, type_, amount, merchant="X"):
    resp = client.post("/transactions", json={
        "account_id": account_id, "date": f"{date}T00:00:00", "type": type_, "amount": amount, "merchant": merchant})
    assert resp.status_code == 201, resp.text


def _goal(client, account_id, **extra):
    resp = client.post("/goals", json={"name": "Maison", "target_amount": 10000, "keyword": "", "account_id": account_id, **extra})
    assert resp.status_code in (200, 201), resp.text
    return client.get("/goals").json()[0]


def test_goal_on_an_account_tracked_by_statements_shows_its_value(client):
    account_id = _account(client)
    _statement(client, account_id, "2026-11-01", 5000)
    _statement(client, account_id, "2026-11-20", 9000)  # à venir

    goal = _goal(client, account_id)

    assert (goal["current_amount"], goal["percentage"]) == (5000, 50)
    assert goal["current_amount"] == client.get(f"/accounts/{account_id}").json()["balance"]


def test_goal_value_is_in_euros(client):
    account_id = _account(client, currency="USD")
    _statement(client, account_id, "2026-11-01", 1080)

    assert _goal(client, account_id)["current_amount"] == 1000


def test_goal_on_a_savings_account_still_shows_its_balance(client):
    account_id = _account(client, "epargne")
    _tx(client, account_id, "2026-01-01", "Solde Initial", 1000)
    _tx(client, account_id, "2026-02-01", "Entree", 500)
    _tx(client, account_id, "2026-12-01", "Entree", 9999)

    assert _goal(client, account_id)["current_amount"] == 1500


def test_goal_filtered_by_keyword_keeps_counting_its_transactions(client):
    account_id = _account(client, "epargne")
    _tx(client, account_id, "2026-01-01", "Solde Initial", 1000)
    _tx(client, account_id, "2026-02-01", "Entree", 500, "MOTO")

    assert _goal(client, account_id, keyword="moto")["current_amount"] == 500


def test_goals_do_not_value_accounts_one_by_one(client, measure_queries):
    accounts = [_account(client) for _ in range(6)]
    for account_id in accounts[:2]:
        _statement(client, account_id, "2026-11-01", 100)
        _goal(client, account_id)
    _, two = measure_queries(lambda: client.get("/goals"))
    for account_id in accounts[2:]:
        _statement(client, account_id, "2026-11-01", 100)
        _goal(client, account_id)
    response, six = measure_queries(lambda: client.get("/goals"))

    assert len(response.json()) == 6
    assert six == two
