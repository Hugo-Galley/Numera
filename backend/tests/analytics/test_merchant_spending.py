"""`GET /analytics/merchant-spending` : dépenses par marchand, recherche et abonnements masqués."""
from datetime import datetime, timedelta

import pytest

from app.models.account import Account
from app.models.category import Category
from app.models.merchant import Merchant
from app.models.recurring_transaction import RecurringTransaction
from app.models.transaction import Transaction
from tests.clock import FROZEN_NOW

pytestmark = pytest.mark.usefixtures("frozen_clock")

URL = "/analytics/merchant-spending"


def _tx(account_id, day, amount, merchant, type_="Sortie", **kw):
    return Transaction(account_id=account_id, date=day, month_label="m", type=type_, merchant=merchant, amount=amount,
                       original_amount=amount, currency="EUR", running_balance=0.0, **kw)


@pytest.fixture
def account(db_session):
    acc = Account(name="Courant", type="courant", currency="EUR", active=True)
    other = Account(name="Compte de Léa", type="courant", currency="EUR", active=True, held_for="Léa")
    mcdo = Merchant(name="McDonald's", icon="utensils", color="#f59e0b")
    subs = Category(name="Abos test", type="depense", role="abonnement")
    invest = Category(name="Bourse test", type="depense", role="investissement")
    db_session.add_all([acc, other, mcdo, subs, invest])
    db_session.flush()
    prime = RecurringTransaction(account_id=acc.id, name="Prime", type="Sortie", amount=7.0, currency="EUR",
                                 frequency="monthly", start_date=datetime(2026, 1, 1), is_active=True)
    db_session.add(prime)
    db_session.flush()
    db_session.add_all([
        _tx(acc.id, datetime(2025, 6, 3), 8.0, "CB MCDO LYON", merchant_id=mcdo.id),
        _tx(acc.id, datetime(2026, 9, 3), 12.0, "CB MCDO PARIS", merchant_id=mcdo.id),
        _tx(acc.id, datetime(2026, 10, 3), 20.0, "CB MCDO PARIS", merchant_id=mcdo.id, reimbursement_offset=5.0),
        _tx(acc.id, datetime(2026, 10, 4), 60.0, "Amazon"),
        _tx(acc.id, datetime(2026, 10, 5), 7.0, "Amazon", recurring_transaction_id=prime.id),
        _tx(acc.id, datetime(2026, 10, 6), 15.0, "Netflix", category_id=subs.id),
        # Hors dépenses : à venir, virement interne, investissement, compte d'un tiers, revenu
        _tx(acc.id, FROZEN_NOW + timedelta(days=3), 999.0, "Amazon"),
        _tx(acc.id, datetime(2026, 10, 10), 999.0, "Livret A", is_transfer=True),
        _tx(acc.id, datetime(2026, 10, 11), 500.0, "Courtier", category_id=invest.id),
        _tx(other.id, datetime(2026, 10, 12), 999.0, "Amazon"),
        _tx(acc.id, datetime(2026, 10, 1), 2000.0, "Virement", type_="Entree"),
    ])
    db_session.commit()
    return acc


def _totals(body):
    return [(r["merchant"], r["total"]) for r in body["items"]]


def test_merchants_ranked_by_spending(client, account):
    body = client.get(URL, params={"year": 2026}).json()
    assert _totals(body) == [("Amazon", 67.0), ("McDonald's", 27.0), ("Netflix", 15.0)]
    mcdo = body["items"][1]
    assert mcdo["months"][8:] == [12.0, 15.0, 0.0, None]
    assert mcdo["years"] == [8.0, 27.0]
    assert mcdo["overall"] == 35.0
    assert (mcdo["icon"], mcdo["color"]) == ("utensils", "#f59e0b")
    assert body["total"] == 109.0
    assert body["hidden_subscriptions"] == 0.0


def test_hide_subscriptions_keeps_the_other_purchases_of_the_merchant(client, account):
    body = client.get(URL, params={"year": 2026, "subscriptions": False}).json()
    assert _totals(body) == [("Amazon", 60.0), ("McDonald's", 27.0)]
    assert body["total"] == 87.0
    assert body["hidden_subscriptions"] == 22.0


def test_search_by_merchant_or_bank_label(client, account):
    body = client.get(URL, params={"year": 2026, "search": "mcdo"}).json()
    assert _totals(body) == [("McDonald's", 27.0)]
    assert body["total"] == 27.0
    assert body["overall_total"] == 35.0
    assert body["summary"] == {"merchants": 1, "purchases": 3, "average_purchase": 11.67,
                               "first_purchase": "2025-06-03", "last_purchase": "2026-10-03"}
    # Un libellé d'une seule ville suffit à trouver le marchand, avec tous ses achats
    assert client.get(URL, params={"year": 2026, "search": "lyon"}).json()["overall_total"] == 35.0


def test_search_keeps_the_average_of_the_full_list(client, account):
    """Chercher ne change pas la moyenne : elle part du premier mois suivi, pas du premier achat chez ce marchand."""
    full = client.get(URL, params={"year": 2026}).json()
    found = client.get(URL, params={"year": 2026, "search": "amazon"}).json()
    assert found["items"][0]["monthly_average"] == full["items"][0]["monthly_average"]
    assert found["years"] == full["years"]


def test_search_without_match(client, account):
    body = client.get(URL, params={"search": "introuvable"}).json()
    assert body["items"] == []
    assert body["total"] == 0.0
    assert body["summary"]["purchases"] == 0


def test_same_totals_as_the_budget(client, account):
    months = client.get(URL, params={"year": 2026}).json()["month_totals"]
    for month in (9, 10):
        budget = client.get("/analytics/budget", params={"month": month, "year": 2026}).json()
        assert months[month - 1] == budget["depenses_reelles"]


def test_query_count_does_not_follow_the_volume(client, db_session, account, measure_queries):
    _, few = measure_queries(lambda: client.get(URL))
    db_session.add_all([
        RecurringTransaction(account_id=account.id, name=f"R{i}", type="Sortie", amount=1.0, currency="EUR", frequency="monthly",
                             start_date=datetime(2026, 1, 1), is_active=True, category_id=1) for i in range(20)])
    db_session.add_all([_tx(account.id, datetime(2022, 1, 5) + timedelta(days=i), 5.0, f"M{i % 40}") for i in range(1500)])
    db_session.commit()
    response, many = measure_queries(lambda: client.get(URL))
    assert response.status_code == 200
    assert many <= few + 2
