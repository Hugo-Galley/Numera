"""`/analytics/tags` : un identifiant de compte ou une date hors limites est une erreur de saisie (422), pas une erreur interne."""
import pytest


@pytest.mark.parametrize("account_id", [2**63, 2**70, -(2**70), 0, -1])
def test_account_id_out_of_range_is_refused(client, account_id):
    assert client.get("/analytics/tags", params={"account_id": account_id}).status_code == 422


def test_unknown_account_id_gives_an_empty_list(client):
    resp = client.get("/analytics/tags", params={"account_id": 2**63 - 1})
    assert (resp.status_code, resp.json()) == (200, [])


@pytest.mark.parametrize("field", ["start_date", "end_date"])
def test_date_out_of_range_is_refused(client, field):
    assert client.get("/analytics/tags", params={field: "0001-01-01"}).status_code == 422
    assert client.get("/analytics/tags", params={field: "2026-11-01"}).status_code == 200
