"""Type d'une récurrence choisi par l'utilisateur : enregistrement, refus, totaux et reste à vivre."""
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.time import now_local
from app.models.account import Account
from app.models.recurring_transaction import RecurringTransaction


@pytest.fixture
def accounts(db_session: Session) -> dict[str, int]:
    rows = {
        "courant": Account(name="Courant", type="courant", currency="EUR", active=True),
        "livret": Account(name="Livret", type="epargne", currency="EUR", active=True),
        "pea": Account(name="PEA", type="investissement", currency="EUR", active=True),
    }
    db_session.add_all(rows.values())
    db_session.commit()
    return {key: account.id for key, account in rows.items()}


def _body(account_id: int, **extra: object) -> dict[str, object]:
    start = (now_local() - timedelta(days=20)).replace(microsecond=0)
    return {"account_id": account_id, "name": "Loyer", "type": "Sortie", "amount": 800, "frequency": "monthly",
            "day_of_month": 3, "start_date": start.isoformat(), **extra}


def _create(client: TestClient, account_id: int, **extra: object) -> dict:
    response = client.post("/recurring-transactions/", json=_body(account_id, **extra))
    assert response.status_code == 200, response.text
    return response.json()


def _insight(client: TestClient, name: str) -> dict:
    data = client.get("/analytics/subscriptions?include_other=true").json()
    return next(s for s in data["subscriptions"] if s["name"] == name)


def test_kind_is_stored_and_can_go_back_to_automatic(client, fresh_db, accounts):
    created = _create(client, accounts["courant"], kind="other")
    assert (created["kind"], created["auto_kind"]) == ("other", "subscriptions")
    assert _insight(client, "Loyer")["kind"] == "other"

    updated = client.patch(f"/recurring-transactions/{created['id']}", json={"kind": None})

    assert updated.status_code == 200
    with fresh_db() as s:
        assert s.get(RecurringTransaction, created["id"]).kind is None
    assert _insight(client, "Loyer")["kind"] == "subscriptions"


def test_kind_is_automatic_when_not_given(client, accounts):
    created = _create(client, accounts["courant"])
    assert (created["kind"], created["auto_kind"]) == (None, "subscriptions")


def test_unknown_kind_is_refused(client, accounts):
    assert client.post("/recurring-transactions/", json=_body(accounts["courant"], kind="loisir")).status_code == 422


@pytest.mark.parametrize("extra", [{"type": "Entree"}, {"transfer": True}])
def test_subscription_must_be_an_expense(client, db_session, accounts, extra):
    fields = {"transfer_to_account_id": accounts["livret"]} if "transfer" in extra else extra
    response = client.post("/recurring-transactions/", json=_body(accounts["courant"], kind="subscriptions", **fields))
    assert response.status_code == 422
    assert db_session.query(RecurringTransaction).count() == 0


def test_partial_update_cannot_make_a_subscription_incoherent(client, fresh_db, accounts):
    created = _create(client, accounts["courant"], kind="subscriptions")
    response = client.patch(f"/recurring-transactions/{created['id']}", json={"type": "Entree"})
    assert response.status_code == 422
    with fresh_db() as s:
        assert s.get(RecurringTransaction, created["id"]).type == "Sortie"


def test_other_tab_keeps_incoming_and_outgoing_apart(client, accounts):
    _create(client, accounts["courant"], kind="other")
    _create(client, accounts["courant"], name="Salaire", type="Entree", amount=2000, kind="other")

    data = client.get("/analytics/subscriptions?include_other=true").json()

    assert data["totals_by_direction"] == {
        "incoming": {"monthly": 2000.0, "annual": 24000.0}, "outgoing": {"monthly": 800.0, "annual": 9600.0}}
    assert "other" not in data["totals_by_kind"]
    reste = client.get("/analytics/reste-a-vivre").json()
    assert (reste["revenus_recurrents"], reste["reste_a_vivre_total"]) == (2000.0, 1200.0)


def test_chosen_investment_is_never_a_charge(client, accounts):
    _create(client, accounts["courant"], name="Or", amount=100, kind="investments")
    data = client.get("/analytics/subscriptions?include_other=true").json()
    assert data["totals_by_kind"]["investments"]["monthly"] == 100.0
    reste = client.get("/analytics/reste-a-vivre").json()
    assert reste["charges_essentielles"] + reste["charges_non_essentielles"] == 0


def test_withdrawals_and_dividends_do_not_inflate_the_invested_total(client, accounts):
    _create(client, accounts["pea"], name="DCA", type="versement", amount=300, kind="investments")
    _create(client, accounts["pea"], name="Coupon", type="dividende", amount=50, kind="investments")
    _create(client, accounts["pea"], name="Retrait", type="retrait", amount=70, kind="investments")
    data = client.get("/analytics/subscriptions?include_other=true").json()
    assert data["totals_by_kind"]["investments"]["monthly"] == 300.0


def test_internal_transfer_in_other_is_not_a_charge(client, accounts):
    _create(client, accounts["courant"], name="Compte joint", kind="other", transfer_to_account_id=accounts["livret"])
    data = client.get("/analytics/subscriptions?include_other=true").json()
    assert data["totals_by_direction"]["outgoing"]["monthly"] == 0
    assert client.get("/analytics/reste-a-vivre").json()["charges_non_essentielles"] == 0
