
import pytest

from app.models.account import Account
from app.models.balance_snapshot import BalanceSnapshot
from tests.clock import FROZEN_NOW

pytestmark = pytest.mark.usefixtures("frozen_clock")


def test_investments_allocation_advanced(client, db_session):
    # Setup accounts with asset allocation info
    acc1 = Account(
        name="PEA Tech",
        type="investissement",
        currency="EUR",
        active=True,
        asset_class="Actions",
        sector="Technologie",
        geographic_zone="Europe"
    )
    acc2 = Account(
        name="CTO US",
        type="investissement",
        currency="EUR",
        active=True,
        asset_class="Actions",
        sector="Technologie",
        geographic_zone="USA"
    )
    acc3 = Account(
        name="Livret A",
        type="epargne", # Should be ignored in this specific endpoint
        currency="EUR",
        active=True
    )
    db_session.add_all([acc1, acc2, acc3])
    db_session.commit()

    # Add snapshots for values
    db_session.add(BalanceSnapshot(account_id=acc1.id, date=FROZEN_NOW, current_value=1000))
    db_session.add(BalanceSnapshot(account_id=acc2.id, date=FROZEN_NOW, current_value=2000))
    db_session.commit()

    response = client.get("/analytics/investments-allocation-advanced")
    assert response.status_code == 200
    data = response.json()

    assert data["total_value_eur"] == 3000

    # Asset Class
    assert len(data["by_asset_class"]) == 1
    assert data["by_asset_class"][0]["name"] == "Actions"
    assert data["by_asset_class"][0]["value"] == 3000

    # Sector
    assert len(data["by_sector"]) == 1
    assert data["by_sector"][0]["name"] == "Technologie"

    # Geographic Zone
    zones = {item["name"]: item["value"] for item in data["by_geographic_zone"]}
    assert zones["USA"] == 2000
    assert zones["Europe"] == 1000


def test_patrimoine_allocation(client, db_session):
    from app.models.transaction import Transaction

    # Setup accounts of different types
    acc1 = Account(name="Courant", type="courant", currency="EUR", active=True, institution="BRED")
    acc2 = Account(name="Livret A", type="epargne", currency="EUR", active=True, institution="Societe Generale")
    acc3 = Account(name="PEA", type="investissement", currency="EUR", active=True)
    db_session.add_all([acc1, acc2, acc3])
    db_session.commit()

    db_session.add(Transaction(
        account_id=acc1.id,
        date=FROZEN_NOW,
        amount=1500.0,
        running_balance=1500.0,
        type="Entree",
        merchant="Salaire",
        month_label="2026-06",
        original_amount=1500.0
    ))
    # Add snapshot for Livret A
    db_session.add(BalanceSnapshot(account_id=acc2.id, date=FROZEN_NOW, current_value=5000))
    # Add snapshot for PEA
    db_session.add(BalanceSnapshot(account_id=acc3.id, date=FROZEN_NOW, current_value=3500))
    db_session.commit()

    response = client.get("/analytics/patrimoine-allocation")
    assert response.status_code == 200
    data = response.json()

    assert data["total_patrimoine"] == 10000
    items = {item["account_name"]: item for item in data["items"]}

    assert items["Courant"]["balance_eur"] == 1500
    assert items["Courant"]["percentage"] == 15.0
    assert items["Courant"]["institution"] == "BRED"

    assert items["Livret A"]["balance_eur"] == 5000
    assert items["Livret A"]["percentage"] == 50.0
    assert items["Livret A"]["institution"] == "Societe Generale"

    assert items["PEA"]["balance_eur"] == 3500
    assert items["PEA"]["percentage"] == 35.0
    assert items["PEA"]["institution"] is None

    # Sous-totaux calculés par le backend (le frontend ne les recalcule plus)
    assert data["by_type"] == [
        {"type": "courant", "total_eur": 1500.0, "percentage": 15.0},
        {"type": "epargne", "total_eur": 5000.0, "percentage": 50.0},
        {"type": "investissement", "total_eur": 3500.0, "percentage": 35.0},
    ]
    assert data["by_institution"] == [
        {"institution": "Societe Generale", "total_eur": 5000.0, "percentage": 50.0},
        {"institution": None, "total_eur": 3500.0, "percentage": 35.0},
        {"institution": "BRED", "total_eur": 1500.0, "percentage": 15.0},
    ]


def test_account_creation_and_update_with_institution(client, db_session):
    # Test Create Account with institution
    payload = {
        "name": "Nouveau Compte SG",
        "type": "courant",
        "currency": "EUR",
        "institution": "Societe Generale"
    }
    response = client.post("/accounts", json=payload)
    assert response.status_code == 201
    created = response.json()
    assert created["institution"] == "Societe Generale"
    account_id = created["id"]

    # Test Update Account institution
    update_payload = {
        "institution": "Boursorama"
    }
    response = client.patch(f"/accounts/{account_id}", json=update_payload)
    assert response.status_code == 200
    updated = response.json()
    assert updated["institution"] == "Boursorama"


