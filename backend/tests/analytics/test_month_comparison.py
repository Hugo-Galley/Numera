"""`GET /analytics/month-comparison` : écarts entre deux mois (page Comparaison), calculés par le backend
à partir des mêmes chiffres que `/analytics/budget` et `/analytics/expenses-by-category`."""
from datetime import datetime

import pytest
from freezegun import freeze_time

from app.models.account import Account
from app.models.category import Category
from app.models.transaction import Transaction


def _tx(account_id, day, type_, amount, merchant, category_id=None):
    return Transaction(account_id=account_id, date=day, month_label="m", type=type_, merchant=merchant, amount=amount,
                       original_amount=amount, currency="EUR", running_balance=0.0, category_id=category_id)


@pytest.fixture()
def data(db_session):
    acc = Account(name="Courant", type="courant", currency="EUR", active=True)
    food = Category(name="Courses", type="depense", color="#22c55e")
    fun = Category(name="Loisirs", type="depense")
    db_session.add_all([acc, food, fun])
    db_session.commit()
    db_session.add_all([
        # Mars : 2 500 € de revenus, 300 € de courses, 50 € de loisirs
        _tx(acc.id, datetime(2026, 3, 1), "Entree", 2500.0, "Salaire"),
        _tx(acc.id, datetime(2026, 3, 10), "Sortie", 300.0, "Lidl", food.id),
        _tx(acc.id, datetime(2026, 3, 12), "Sortie", 50.0, "Cinéma", fun.id),
        # Février : 2 000 € de revenus, 250 € de courses
        _tx(acc.id, datetime(2026, 2, 1), "Entree", 2000.0, "Salaire"),
        _tx(acc.id, datetime(2026, 2, 10), "Sortie", 250.0, "Lidl", food.id),
    ])
    db_session.commit()


@freeze_time("2026-04-15")
def test_month_comparison_gaps_and_categories(client, data):
    params = {"month_a": 3, "year_a": 2026, "month_b": 2, "year_b": 2026}
    body = client.get("/analytics/month-comparison", params=params).json()

    budget_a = client.get("/analytics/budget", params={"month": 3, "year": 2026}).json()
    budget_b = client.get("/analytics/budget", params={"month": 2, "year": 2026}).json()
    assert body["period_a"] == {"month": 3, "year": 2026, "income": budget_a["revenus_totaux"],
                                "expenses": budget_a["depenses_reelles"], "savings": budget_a["epargne_realisee"]}
    assert body["period_b"]["income"] == budget_b["revenus_totaux"]

    # Revenus +500 € (+25 %), dépenses +100 € (350 contre 250 : +40 %)
    assert body["income"] == {"diff": 500.0, "diff_pct": 25.0}
    assert body["expenses"] == {"diff": 100.0, "diff_pct": 40.0}
    assert body["savings"]["diff"] == round(budget_a["epargne_realisee"] - budget_b["epargne_realisee"], 2)

    rows = [(r["category"]["name"], r["total_a"], r["total_b"], r["diff"], r["diff_pct"]) for r in body["categories"]]
    assert rows == [("Courses", 300.0, 250.0, 50.0, 20.0), ("Loisirs", 50.0, 0.0, 50.0, None)]
    assert body["categories"][0]["category"]["color"] == "#22c55e"


def test_month_comparison_validates_months(client):
    params = {"month_a": 13, "year_a": 2026, "month_b": 2, "year_b": 2026}
    assert client.get("/analytics/month-comparison", params=params).status_code == 422
