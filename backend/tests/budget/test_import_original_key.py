"""Rejouer un relevé après une retouche manuelle : la clé du fichier est figée à l'import, rien n'est recréé."""
import pytest

from app.models.transaction import Transaction

CSV = "Date;Type;Commercant;Montant\n05/01/2026;Sortie;CB AMAZON 123;42,50\n06/01/2026;Sortie;CB FNAC;10\n"


@pytest.fixture
def account_id(client):
    return client.post("/accounts", json={"name": "Courant", "type": "courant", "currency": "EUR"}).json()["id"]


def _post(client, account_id, route="commit"):
    response = client.post(f"/import/{route}", data={"account_id": str(account_id)},
                           files={"file": ("releve.csv", CSV.encode(), "text/csv")})
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.parametrize("change", [
    {"date": "2026-01-03T00:00:00"}, {"amount": 45.0}, {"date": "2026-01-04T00:00:00", "amount": 1.0, "merchant": "X"}])
def test_replay_after_a_manual_correction_adds_nothing(client, db_session, account_id, change):
    assert _post(client, account_id)["imported"] == 2
    tx = db_session.query(Transaction).filter_by(merchant="CB AMAZON 123").one()
    assert client.patch(f"/transactions/{tx.id}", json=change).status_code == 200
    assert _post(client, account_id, "preview")["duplicate_rows"] == 2
    again = _post(client, account_id)
    assert (again["imported"], again["skipped"]) == (0, 2)
    assert db_session.query(Transaction).count() == 2


def test_entry_typed_by_hand_still_counts_as_a_duplicate(client, db_session, account_id):
    client.post("/transactions", json={"account_id": account_id, "date": "2026-01-06T00:00:00", "type": "Sortie",
                                       "amount": 10, "merchant": "CB FNAC"})
    assert _post(client, account_id)["imported"] == 1


def test_deleted_csv_row_can_be_imported_again(client, db_session, account_id):
    _post(client, account_id)
    tx = db_session.query(Transaction).filter_by(merchant="CB FNAC").one()
    client.delete(f"/transactions/{tx.id}")
    assert _post(client, account_id)["imported"] == 1
