"""Investissements d'un mois : borne de fin exclusive, une opération du 1er à minuit n'appartient qu'à son mois (règle 12)."""
import pytest

pytestmark = pytest.mark.usefixtures("frozen_clock")  # 16 novembre 2026


def _account(client, type_):
    return client.post("/accounts", json={"name": type_, "type": type_, "currency": "EUR"}).json()["id"]


def _deposited(client, month=None):
    params = {"month": month, "year": 2026} if month else {}
    return client.get("/analytics/investments", params=params).json()["items"][0]["total_verse"]


def test_operation_on_the_first_at_midnight_counts_once(client):
    account_id = _account(client, "investissement")
    resp = client.post("/investment-transactions", json={
        "account_id": account_id, "date": "2026-11-01T00:00:00", "type": "versement", "amount": 1000})
    assert resp.status_code == 201, resp.text

    assert (_deposited(client, 10), _deposited(client, 11)) == (0, 1000)


def test_bank_entry_on_the_first_at_midnight_counts_once(client):
    account_id = _account(client, "assurance_vie")
    resp = client.post("/transactions", json={
        "account_id": account_id, "date": "2026-11-01T00:00:00", "type": "Entree", "amount": 700, "merchant": "VERSEMENT"})
    assert resp.status_code == 201, resp.text

    assert (_deposited(client, 10), _deposited(client, 11)) == (0, 700)


@pytest.mark.parametrize(("date", "expected"), [("2026-11-16T22:00:00", 700), ("2026-11-17T00:00:00", 0)])
def test_whole_history_stops_at_the_end_of_today(client, date, expected):
    account_id = _account(client, "assurance_vie")
    client.post("/transactions", json={"account_id": account_id, "date": date, "type": "Entree", "amount": 700, "merchant": "VERSEMENT"})

    assert _deposited(client) == expected
    assert client.get(f"/analytics/investments/{account_id}").json()["totals"]["total_verse"] == expected


def test_performance_history_ignores_upcoming_flows_and_statements(client):
    account_id = _account(client, "assurance_vie")
    for date, value in (("2026-11-10T00:00:00", 1000), ("2026-11-20T00:00:00", 2000)):
        client.post("/balance-snapshots", json={"account_id": account_id, "date": date, "current_value": value})

    items = client.get(f"/analytics/investments/{account_id}/performance-history").json()["items"]

    assert [i["current_value"] for i in items] == [1000]
