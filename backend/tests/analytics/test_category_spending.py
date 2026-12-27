"""`GET /analytics/category-spending` : dépenses de chaque catégorie, mois par mois et année par année."""
from datetime import datetime, timedelta

import pytest

from app.models.account import Account
from app.models.category import Category
from app.models.transaction import Transaction
from app.models.transaction_split import TransactionSplit
from tests.clock import FROZEN_NOW

pytestmark = pytest.mark.usefixtures("frozen_clock")

URL = "/analytics/category-spending"


def _tx(account_id, day, amount, category_id=None, type_="Sortie", merchant="Lidl", **kw):
    return Transaction(account_id=account_id, date=day, month_label="m", type=type_, merchant=merchant, amount=amount,
                       original_amount=amount, currency="EUR", running_balance=0.0, category_id=category_id, **kw)


@pytest.fixture
def data(db_session):
    acc = Account(name="Courant", type="courant", currency="EUR", active=True)
    other = Account(name="Compte de Léa", type="courant", currency="EUR", active=True, held_for="Léa")
    food = Category(name="Courses test", type="depense", color="#22c55e")
    fun = Category(name="Loisirs test", type="depense")
    invest = Category(name="Bourse test", type="depense", role="investissement")
    archived = Category(name="Ancienne test", type="depense", archived=True)
    db_session.add_all([acc, other, food, fun, invest, archived])
    db_session.commit()
    split = _tx(acc.id, datetime(2026, 10, 8), 100.0, food.id)
    db_session.add_all([
        _tx(acc.id, datetime(2025, 10, 3), 80.0, food.id),
        _tx(acc.id, datetime(2026, 9, 3), 300.0, food.id, reimbursement_offset=50.0),
        split,
        _tx(acc.id, datetime(2026, 10, 9), 12.0),
        _tx(acc.id, datetime(2026, 11, 2), 40.0, fun.id),
        # Hors dépenses : à venir, virement interne, épargne, compte d'un tiers, revenu
        _tx(acc.id, FROZEN_NOW + timedelta(days=3), 999.0, food.id),
        _tx(acc.id, datetime(2026, 10, 10), 999.0, food.id, is_transfer=True),
        _tx(acc.id, datetime(2026, 10, 11), 500.0, invest.id),
        _tx(other.id, datetime(2026, 10, 12), 999.0, food.id),
        _tx(acc.id, datetime(2026, 10, 1), 2000.0, type_="Entree", merchant="Virement"),
    ])
    db_session.flush()
    db_session.add_all([
        TransactionSplit(transaction_id=split.id, category_id=food.id, amount=75.0),
        TransactionSplit(transaction_id=split.id, category_id=fun.id, amount=25.0),
    ])
    db_session.commit()


def _by_name(body):
    return {r["category"]["name"]: r for r in body["items"]}


def test_monthly_and_yearly_amounts(client, data):
    body = client.get(URL, params={"year": 2026}).json()
    rows = _by_name(body)

    assert body["years"] == [2025, 2026]
    assert body["base_currency"] == "EUR"
    assert body["current"] == {"year": 2026, "month": 11}
    assert rows["Courses test"]["months"][8:] == [250.0, 75.0, 0.0, None]
    assert rows["Courses test"]["years"] == [80.0, 325.0]
    assert rows["Loisirs test"]["months"][8:] == [0.0, 25.0, 40.0, None]
    assert rows["Courses test"]["category"]["color"] == "#22c55e"
    assert [r["total"] for r in body["items"] if r["category"]["id"] is None] == [12.0]
    assert "Bourse test" not in rows  # argent mis de côté : pas une dépense
    assert "Ancienne test" not in rows  # archivée et jamais utilisée


def test_defaults_to_the_current_year(client, data):
    body = client.get(URL).json()
    assert body["year"] == 2026
    assert body == client.get(URL, params={"year": 2026}).json()


@pytest.mark.parametrize("mode", ["civil", "salary"])
def test_same_figures_as_the_monthly_budget(client, db_session, data, mode):
    """Chaque colonne égale les dépenses réelles du mois, y compris en mois de paie."""
    account = db_session.query(Account).filter(Account.name == "Courant").one()
    salary = db_session.query(Category).filter(Category.role == "salaire").first()
    if salary is None:
        salary = Category(name="Salaire test", type="revenu", role="salaire")
        db_session.add(salary)
        db_session.flush()
    db_session.add_all([
        _tx(account.id, datetime(2026, month, 28), 2000.0, salary.id, type_="Entree", merchant="Salaire") for month in (8, 9, 10)
    ] + [_tx(account.id, datetime(2026, 9, 29), 33.0)])
    db_session.commit()
    assert client.put("/analytics/budget-period", json={"mode": mode}).status_code == 200

    body = client.get(URL, params={"year": 2026}).json()
    months = body["month_totals"]
    assert months[9 if mode == "salary" else 8] >= 33.0
    for month in (8, 9, 10, 11):
        budget = client.get("/analytics/budget", params={"month": month, "year": 2026}).json()
        assert months[month - 1] == budget["depenses_reelles"], month


def test_query_count_does_not_follow_the_volume(client, db_session, data, measure_queries):
    _, few = measure_queries(lambda: client.get(URL, params={"year": 2026}))
    account = db_session.query(Account).filter(Account.name == "Courant").one()
    categories = [Category(name=f"Cat {i}", type="depense") for i in range(20)]
    db_session.add_all(categories)
    db_session.flush()
    db_session.add_all([
        _tx(account.id, datetime(2022, 1, 5) + timedelta(days=i), 5.0, categories[i % 20].id) for i in range(1500)
    ])
    db_session.commit()
    response, many = measure_queries(lambda: client.get(URL, params={"year": 2026}))
    assert response.status_code == 200
    assert many <= few + 1


def test_rejects_an_invalid_year(client):
    assert client.get(URL, params={"year": 1800}).status_code == 422
