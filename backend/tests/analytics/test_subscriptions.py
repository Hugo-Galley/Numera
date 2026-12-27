from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.account import Account
from app.models.recurring_transaction import RecurringTransaction
from app.models.transaction import Transaction
from app.services.analytics import subscriptions
from tests.clock import FROZEN_NOW

pytestmark = pytest.mark.usefixtures("frozen_clock")


def test_subscriptions_analytics(client: TestClient, db_session: Session):
    # Setup
    account = Account(name="Checking", type="courant", currency="EUR", active=True)
    db_session.add(account)
    db_session.commit()

    # 1. Real Recurring Transaction
    rd = RecurringTransaction(
        account_id=account.id,
        name="Netflix",
        type="Sortie",
        amount=15.99,
        currency="EUR",
        frequency="monthly",
        day_of_month=1,
        start_date=FROZEN_NOW - timedelta(days=60),
        is_active=True,
        logo="si:netflix"
    )
    db_session.add(rd)
    db_session.commit()

    # 2. Repeated transactions (Potential subscription)
    # Merchant "Spotify", 9.99, twice
    for i in range(2):
        tx = Transaction(
            account_id=account.id,
            date=FROZEN_NOW - timedelta(days=30 * (i+1)),
            month_label="Test",
            type="Sortie",
            merchant="Spotify",
            amount=9.99,
            original_amount=9.99,
            currency="EUR",
            running_balance=100
        )
        db_session.add(tx)

    db_session.commit()

    response = client.get("/analytics/subscriptions")
    assert response.status_code == 200, response.json()
    data = response.json()

    # Check Netflix
    netflix = next(s for s in data["subscriptions"] if s["name"] == "Netflix")
    assert netflix["is_recurring_entity"] is True
    assert netflix["monthly_cost"] == 15.99
    assert netflix["logo"] == "si:netflix"

    # Check Spotify (potential)
    spotify = next(s for s in data["subscriptions"] if s["name"] == "Spotify")
    assert spotify["is_recurring_entity"] is False
    assert spotify["status"] == "potential"
    assert spotify["monthly_cost"] == 9.99

    # Totals : seules les récurrences confirmées comptent (Spotify détecté est listé, pas compté)
    assert data["total_monthly"] == 15.99


@pytest.mark.parametrize("scoped", [True, False])
def test_detected_subscription_cost_is_in_euros(client: TestClient, db_session: Session, monkeypatch, scoped):
    """`monthly_cost` et `annual_cost` sont en euros pour toutes les lignes, abonnements détectés compris."""
    async def rates(_base: str = "EUR"):
        return {"EUR": 1.0, "USD": 1.25}

    monkeypatch.setattr(subscriptions, "get_exchange_rates", rates)
    account = Account(name="Compte US", type="courant", currency="USD", active=True)
    db_session.add(account)
    db_session.commit()
    for i in range(2):
        db_session.add(Transaction(
            account_id=account.id, date=FROZEN_NOW - timedelta(days=30 * (i + 1)), month_label="Test", type="Sortie",
            merchant="Hulu", amount=10.0, original_amount=10.0, currency="USD", running_balance=100,
        ))
    db_session.commit()

    params = {"account_id": account.id} if scoped else {}
    [hulu] = client.get("/analytics/subscriptions", params=params).json()["subscriptions"]

    assert hulu["status"] == "potential"
    assert hulu["amount"] == 10.0  # montant prélevé, dans la devise du compte : sert à retrouver les opérations
    assert hulu["monthly_cost"] == 8.0
    assert hulu["annual_cost"] == 96.0


def test_ignore_subscription(client: TestClient, db_session: Session):
    # Setup
    account = Account(name="Checking", type="courant", currency="EUR", active=True)
    db_session.add(account)
    db_session.commit()

    # Potential subscription: "Disney+", 8.99, twice
    for i in range(2):
        tx = Transaction(
            account_id=account.id,
            date=FROZEN_NOW - timedelta(days=30 * (i+1)),
            month_label="Test",
            type="Sortie",
            merchant="Disney+",
            amount=8.99,
            original_amount=8.99,
            currency="EUR",
            running_balance=100
        )
        db_session.add(tx)
    db_session.commit()

    # Verify it's detected
    response = client.get("/analytics/subscriptions")
    assert any(s["name"] == "Disney+" for s in response.json()["subscriptions"])

    # Même détection, même réponse que le Centre d'Actions
    [disney] = [s for s in response.json()["subscriptions"] if s["name"] == "Disney+"]
    assert (disney["status"], disney["frequency"], disney["detected"]["occurrences"]) == ("potential", "monthly", 2)
    answer = {"account_id": disney["detected"]["account_id"], "key": disney["detected"]["key"], "answer": "no"}
    assert client.post("/recurring-transactions/detected/answer", json=answer).status_code == 200

    # Verify it's gone
    response = client.get("/analytics/subscriptions")
    assert not any(s["name"] == "Disney+" for s in response.json()["subscriptions"])


def test_subscriptions_expose_totals_by_kind(client: TestClient, db_session: Session):
    """Totaux par onglet (abonnements, investissements, autres) calculés par le backend, pas par le front."""
    from app.models.category import Category

    account = Account(name="Checking", type="courant", currency="EUR", active=True)
    invest = Category(name="Investissement", type="depense", role="investissement")
    db_session.add_all([account, invest])
    db_session.commit()

    def rec(name, amount, type_="Sortie", **extra):
        db_session.add(RecurringTransaction(
            account_id=account.id, name=name, type=type_, amount=amount, currency="EUR", frequency="monthly",
            day_of_month=1, start_date=FROZEN_NOW - timedelta(days=60), **extra,
        ))

    rec("Netflix", 10.0, is_active=True)
    rec("Salle", 30.0, is_active=False)  # en pause : hors total
    rec("PEA mensuel", 200.0, is_active=True, category_id=invest.id)
    rec("Salaire", 2000.0, "Entree", is_active=True)
    db_session.commit()

    data = client.get("/analytics/subscriptions", params={"include_other": "true"}).json()
    by_name = {s["name"]: s for s in data["subscriptions"]}
    assert by_name["Netflix"]["kind"] == "subscriptions"
    assert by_name["PEA mensuel"]["kind"] == "investments"
    assert by_name["Salaire"]["kind"] == "other"
    totals = data["totals_by_kind"]
    assert totals["subscriptions"] == {"monthly": 10.0, "annual": 120.0}
    assert totals["investments"] == {"monthly": 200.0, "annual": 2400.0}
    assert data["totals_by_direction"]["incoming"] == {"monthly": 2000.0, "annual": 24000.0}
    assert data["total_monthly"] == 10.0
    assert data["total_annual"] == 120.0


def _essentials_setup(db_session: Session):
    from app.models.category import Category

    account = Account(name="Checking", type="courant", currency="EUR", active=True)
    livret = Account(name="Livret", type="epargne", currency="EUR", active=True)
    assurance = Category(name="Assurances", type="depense")
    abonnement = Category(name="Abonnement", type="depense", role="abonnement")
    epargne = Category(name="Epargne", type="depense", role="epargne")
    db_session.add_all([account, livret, assurance, abonnement, epargne])
    db_session.commit()

    def rec(name, amount, type_="Sortie", frequency="monthly", **extra):
        rd = RecurringTransaction(
            account_id=account.id, name=name, type=type_, amount=amount, currency="EUR", frequency=frequency,
            day_of_month=1, start_date=FROZEN_NOW - timedelta(days=60), is_active=extra.pop("is_active", True),
            **extra,
        )
        db_session.add(rd)
        return rd

    rows = {
        "MAIF": rec("MAIF", 120.0, frequency="quarterly", category_id=assurance.id),  # 40 / mois, essentiel auto
        "Claude": rec("Claude", 20.0, category_id=abonnement.id),  # non essentiel auto
        "Free": rec("Free", 20.0, category_id=abonnement.id, is_essential=True),  # essentiel manuel
        "Salle": rec("Salle", 30.0, category_id=abonnement.id, is_active=False),  # en pause : hors totaux
        "Livret": rec("Livret", 300.0, category_id=epargne.id),  # épargne : hors charges
        "Virement": rec("Virement", 100.0, transfer_to_account_id=livret.id),  # virement interne : hors charges
        "Salaire": rec("Salaire", 2500.0, "Entree"),
    }
    db_session.commit()
    return rows


def test_subscriptions_carry_effective_essential_flag_and_totals(client: TestClient, db_session: Session):
    rows = _essentials_setup(db_session)

    data = client.get("/analytics/subscriptions").json()
    by_name = {s["name"]: s for s in data["subscriptions"]}
    assert by_name["MAIF"]["is_essential"] is True
    assert by_name["MAIF"]["is_essential_source"] == "auto"
    assert by_name["Claude"]["is_essential"] is False
    assert by_name["Claude"]["is_essential_source"] == "auto"
    assert by_name["Free"]["is_essential"] is True
    assert by_name["Free"]["is_essential_source"] == "manual"
    assert by_name["Free"]["recurring_id"] == rows["Free"].id
    assert data["totals_by_essential"] == {
        "essential": {"monthly": 60.0, "annual": 720.0},
        "non_essential": {"monthly": 20.0, "annual": 240.0},
    }


def test_patch_is_essential_then_back_to_auto(client: TestClient, db_session: Session):
    rows = _essentials_setup(db_session)
    rid = rows["MAIF"].id

    assert client.patch(f"/recurring-transactions/{rid}", json={"is_essential": False}).status_code == 200
    db_session.expire_all()
    assert db_session.get(RecurringTransaction, rid).is_essential is False
    maif = next(s for s in client.get("/analytics/subscriptions").json()["subscriptions"] if s["name"] == "MAIF")
    assert maif["is_essential"] is False
    assert maif["is_essential_source"] == "manual"

    assert client.patch(f"/recurring-transactions/{rid}", json={"is_essential": None}).status_code == 200
    db_session.expire_all()
    assert db_session.get(RecurringTransaction, rid).is_essential is None
    maif = next(s for s in client.get("/analytics/subscriptions").json()["subscriptions"] if s["name"] == "MAIF")
    assert maif["is_essential"] is True
    assert maif["is_essential_source"] == "auto"


def test_reste_a_vivre_route(client: TestClient, db_session: Session):
    _essentials_setup(db_session)

    data = client.get("/analytics/reste-a-vivre").json()
    assert data == {
        "revenus_recurrents": 2500.0,
        "charges_essentielles": 60.0,
        "charges_non_essentielles": 20.0,
        "reste_a_vivre_essentiel": 2440.0,
        "reste_a_vivre_total": 2420.0,
    }


def test_detected_yearly_cost_is_spread_over_the_year_and_never_counted(client: TestClient, db_session: Session):
    account = Account(name="Checking", type="courant", currency="EUR", active=True)
    db_session.add(account)
    db_session.commit()
    for days_ago in (30, 395):
        db_session.add(Transaction(
            account_id=account.id, date=FROZEN_NOW - timedelta(days=days_ago), month_label="Test", type="Sortie",
            merchant="Domaine perso", amount=24.0, original_amount=24.0, currency="EUR", running_balance=0))
    db_session.commit()

    data = client.get("/analytics/subscriptions").json()

    [domain] = data["subscriptions"]
    assert (domain["status"], domain["frequency"], domain["monthly_cost"], domain["annual_cost"]) == ("potential", "yearly", 2.0, 24.0)
    assert data["total_monthly"] == data["totals_by_kind"]["subscriptions"]["monthly"] == 0
