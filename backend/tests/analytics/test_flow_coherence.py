"""Un même mois lu par toutes les routes : mêmes revenus, mêmes dépenses, même solde.

Taux du dollar : 1 € = 2 $ le 6 octobre, 1,25 $ le 20 octobre, 1,60 $ en novembre, 1,08 $ aujourd'hui (taux de secours).
Octobre, en euros au taux de chaque jour : revenus 2000 + 300 $ / 2 = 2150, + 10 de dividende (20 $ / 2) = 2160 ;
dépenses 600 (loyer) + 100 $ / 2 + 100 $ / 1,25 + 45 sans catégorie = 775 ; solde 1385."""
from datetime import date

import pytest

from app.models.exchange_rate import HistoricalExchangeRate
from tests.api_data import account, budget, category, get, kpi, ok, operation, sankey_sides, series, transaction

pytestmark = pytest.mark.usefixtures("frozen_clock")

OCTOBER = {"month": 10, "year": 2026}


@pytest.fixture(autouse=True)
def dated_rates(db_session):
    for day, rate in ((date(2026, 10, 6), 2.0), (date(2026, 10, 20), 1.25), (date(2026, 11, 5), 1.6)):
        db_session.add(HistoricalExchangeRate(date=day, currency="USD", rate=rate))
    db_session.commit()


@pytest.fixture
def month(client, db_session):
    checking, us = account(client), account(client, "US", currency="USD")
    broker = account(client, "Broker", "investissement", "USD")
    rent = category(db_session, "Logement")
    leisure = category(db_session, "Loisirs")
    transaction(client, checking, "2026-10-05", "Entree", 2000, "PAIE")
    transaction(client, checking, "2026-10-06", "Sortie", 600, "LOYER", category_id=rent)
    transaction(client, checking, "2026-10-07", "Sortie", 45, "INCONNU")
    transaction(client, us, "2026-10-06", "Entree", 300, "PAY", currency="USD")
    transaction(client, us, "2026-10-06", "Sortie", 100, "HOTEL", currency="USD", category_id=leisure, is_exceptional=True)
    transaction(client, us, "2026-10-20", "Sortie", 100, "TAXI", currency="USD", category_id=leisure)
    operation(client, broker, "2026-10-06", "dividende", 20, currency="USD", ticker="AAPL")
    return {"checking": checking, "us": us, "broker": broker}


def _income_and_expenses(client, **view):
    """(revenus, dépenses) du mois d'octobre sur chaque route."""
    figures, history, line = budget(client, 10, **view), kpi(client, 10, **view), series(client, 10, **view)
    flow = get(client, "/analytics/money-flow", **OCTOBER, **view)
    incoming, outgoing = sankey_sides(client, 10, **view)
    report = get(client, "/analytics/monthly-report", **OCTOBER, **view)
    saved = outgoing.get("Reste sur le compte", 0) + outgoing.get("Épargne", 0)  # « Épargne » : compte de placement
    seen = {
        "budget": (figures["revenus_totaux"], figures["depenses_totales"]),
        "kpi-history": (history["revenus"], history["depenses"]),
        "timeseries": (line["income"], line["expense"]),
        "money-flow": (flow["income"], round(flow["income"] - flow["remainder"]["amount"], 2)),
        "sankey": (round(sum(incoming.values()), 2), round(sum(outgoing.values()) - saved, 2)),
        "rapport": (report["income"], report["expenses"]),
    }
    if not view:
        review = get(client, "/month-review", **OCTOBER)["budget"]
        wrapped = next(m for m in get(client, "/analytics/wrapped", year=2026)["months"] if m["month"] == 10)
        compared = get(client, "/analytics/month-comparison", month_a=10, year_a=2026, month_b=9, year_b=2026)["period_a"]
        seen |= {
            "revue": (review["income"], review["real_expenses"]),
            "bilan annuel": (wrapped["income"], wrapped["real_expenses"]),
            "comparaison": (compared["income"], compared["expenses"]),
        }
    return seen


def test_every_global_view_gives_the_same_income_and_expenses(client, month):
    seen = _income_and_expenses(client)

    assert seen == dict.fromkeys(seen, (2160, 775))


def test_breakdowns_add_up_to_the_same_expenses(client, month):
    categories = get(client, "/analytics/expenses-by-category", **OCTOBER)
    merchants = {m["merchant"]: m["total"] for m in get(client, "/analytics/top-merchants", **OCTOBER)["items"]}

    assert categories["total"] == 775
    assert {i["category"]["name"]: i["total"] for i in categories["items"]} == {
        "Logement": 600, "Loisirs": 130, "Sans catégorie": 45}
    assert merchants == {"LOYER": 600, "TAXI": 80, "HOTEL": 50, "INCONNU": 45}
    assert get(client, "/analytics/monthly-report", **OCTOBER)["exceptional_expenses"] == 50
    assert get(client, "/month-review", **OCTOBER)["budget"]["exceptional_expenses"] == 50


def test_dividends_are_the_same_everywhere(client, month):
    assert get(client, "/analytics/dividends")["totals"]["net_eur"] == 10
    assert get(client, "/analytics/wrapped", year=2026)["totals"]["dividends"] == 10
    assert budget(client, 10)["interets_totaux"] == kpi(client, 10)["interets"] == 10


def test_capped_category_uses_the_rate_of_each_expense(client, db_session, month):
    from app.models.category import Category

    db_session.get(Category, category(db_session, "Loisirs")).monthly_limit = 200
    db_session.commit()

    [alert] = get(client, "/analytics/budget-alerts", **OCTOBER)
    assert (alert["monthly_spent"], alert["annual_spent"]) == (130, 130)


def test_view_of_a_foreign_account_stays_in_its_currency(client, month):
    """300 $ reçus, 200 $ dépensés : jamais de dollars moins des euros, et la réponse dit la devise."""
    view = {"account_id": month["us"]}
    seen = _income_and_expenses(client, **view)
    params = {**OCTOBER, **view}

    assert seen == dict.fromkeys(seen, (300, 200))
    assert get(client, "/analytics/expenses-by-category", **params)["total"] == 200
    assert get(client, "/analytics/top-merchants", **params)["items"][0]["total"] == 100
    assert get(client, "/analytics/monthly-report", **params)["exceptional_expenses"] == 100
    for path, extra in (("budget", params), ("money-flow", params), ("sankey", params), ("monthly-report", params),
                        ("expenses-by-category", params), ("top-merchants", params), ("timeseries", {"year": 2026, **view})):
        assert get(client, f"/analytics/{path}", **extra)["base_currency"] == "USD", path
    assert kpi(client, 10, **view)["base_currency"] == "USD"


def test_global_views_say_they_are_in_euros(client, month):
    for path, extra in (("budget", OCTOBER), ("money-flow", OCTOBER), ("sankey", OCTOBER), ("monthly-report", OCTOBER),
                        ("expenses-by-category", OCTOBER), ("top-merchants", OCTOBER), ("timeseries", {"year": 2026})):
        assert get(client, f"/analytics/{path}", **extra)["base_currency"] == "EUR", path


def test_large_expense_of_a_foreign_account_is_written_in_its_currency(client):
    us = account(client, "US", currency="USD")
    transaction(client, us, "2026-10-06", "Sortie", 900, "HOTEL", currency="USD")

    insights = get(client, "/analytics/insights", **OCTOBER, account_id=us)["insights"]

    [large] = [i for i in insights if i["key"].startswith("large-expense")]
    assert "$" in large["description"]
    assert "€" not in large["description"]
    assert (large["value"], large["unit"]) == (900, "$")


def test_securities_account_view_is_the_same_everywhere(client):
    """Compte titres : versement 400 et dividende 20 reçus, retrait 50 sorti (aucune transaction bancaire)."""
    pea = account(client, "PEA", "investissement")
    operation(client, pea, "2026-10-06", "versement", 400)
    operation(client, pea, "2026-10-07", "dividende", 20, ticker="CS.PA")
    operation(client, pea, "2026-10-08", "retrait", 50)

    seen = _income_and_expenses(client, account_id=pea)

    assert seen == dict.fromkeys(seen, (420, 50))
    assert budget(client, 10, account_id=pea)["interets_totaux"] == kpi(client, 10, account_id=pea)["interets"] == 20
    assert kpi(client, 10, account_id=pea)["depenses_reelles"] == budget(client, 10, account_id=pea)["depenses_reelles"] == 50


def test_dividend_alone_opens_the_history(client):
    """Aucune transaction bancaire : le dividende du budget doit aussi paraître dans l'historique."""
    pea = account(client, "PEA", "investissement")
    operation(client, pea, "2026-10-07", "dividende", 20, ticker="CS.PA")

    assert budget(client, 10)["revenus_totaux"] == 20
    assert kpi(client, 10)["revenus"] == series(client, 10)["income"] == 20


def test_sankey_shows_uncategorized_expenses(client, month):
    """Sans nœud dédié, une dépense sans catégorie grossissait l'épargne."""
    _, outgoing = sankey_sides(client, 10)

    assert outgoing["Sans catégorie"] == 45
    assert outgoing["Reste sur le compte"] == budget(client, 10)["solde_du_mois"] == 1385


def test_overdraft_fees_are_not_interest_received(client, db_session):
    checking = account(client)
    interest = category(db_session, "Interets", "revenu")
    transaction(client, checking, "2026-10-06", "Sortie", 15, "AGIOS", category_id=interest)
    transaction(client, checking, "2026-10-07", "Interets", 40, "INTERETS")

    for view in ({}, {"account_id": checking}):
        assert (budget(client, 10, **view)["interets_totaux"], kpi(client, 10, **view)["interets"]) == (40, 40)


def test_categorized_interest_counts_in_the_account_view(client, db_session):
    savings = account(client, "Livret", "epargne")
    interest = category(db_session, "Interets", "revenu")
    transaction(client, savings, "2026-10-06", "Entree", 25, "INTERETS 2026", category_id=interest)

    for view in ({}, {"account_id": savings}):
        assert (budget(client, 10, **view)["interets_totaux"], kpi(client, 10, **view)["interets"]) == (25, 25)


def test_life_insurance_outflow_is_outside_the_budget_everywhere(client, db_session):
    """Sortie d'une assurance-vie : hors dépenses du budget, donc hors du plafond et des « grosses dépenses »."""
    from app.models.category import Category

    checking, insurance = account(client), account(client, "AV", "assurance_vie")
    fees = category(db_session, "Frais")
    db_session.get(Category, fees).monthly_limit = 100
    db_session.commit()
    transaction(client, checking, "2026-10-05", "Entree", 2000, "PAIE")
    transaction(client, checking, "2026-10-06", "Sortie", 20, "BANQUE", category_id=fees)
    transaction(client, insurance, "2026-10-07", "Sortie", 5000, "RACHAT", category_id=fees)

    assert budget(client, 10)["depenses_totales"] == 20
    assert get(client, "/analytics/budget-alerts", **OCTOBER)[0]["monthly_spent"] == 20
    insights = get(client, "/analytics/insights", **OCTOBER)["insights"]
    assert [i["key"] for i in insights if i["key"].startswith("large-expense")] == []


def test_yearly_review_converts_a_foreign_subscription(client):
    """Abonnement à 10,80 $ par mois : 10 € au taux du jour, comme sur la page des abonnements."""
    checking = account(client)
    ok(client.post("/recurring-transactions/", json={
        "account_id": checking, "name": "GPT", "type": "Sortie", "amount": 10.8, "currency": "USD", "frequency": "monthly",
        "day_of_month": 6, "start_date": "2026-10-06T00:00:00", "auto_generate": True}))

    [subscription] = get(client, "/analytics/wrapped", year=2026)["new_subscriptions"]

    assert subscription["monthly_cost"] == get(client, "/analytics/subscriptions")["total_monthly"] == 10
