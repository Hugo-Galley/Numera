"""Compte détenu pour un tiers : aucune vue globale ne change quand on l'ajoute, et sa propre vue reste complète.

Moi : 2000 € reçus et 500 € dépensés. Papa : 900 € + 40 € d'intérêts reçus et 300 € dépensés."""
import pytest

from app.models.category import Category
from tests.api_data import account, budget, category, get, kpi, operation, recurring, sankey_sides, series, transaction
from tests.comptes.test_third_party_accounts import _dividend, _securities_account, offline_market  # noqa: F401

pytestmark = pytest.mark.usefixtures("frozen_clock")

NOVEMBER = {"month": 11, "year": 2026}  # FROZEN_NOW : 16 novembre 2026

# Toutes les lectures globales du budget, des flux et du patrimoine
GLOBAL_READS = [
    ("/analytics/budget", NOVEMBER),
    ("/analytics/budget", {}),
    ("/analytics/kpi-history", {"months_count": 24}),
    ("/analytics/timeseries", {"year": 2026}),
    ("/analytics/timeseries", {"year": 2024}),
    ("/analytics/money-flow", NOVEMBER),
    ("/analytics/sankey", NOVEMBER),
    ("/analytics/expenses-by-category", NOVEMBER),
    ("/analytics/budget-alerts", NOVEMBER),
    ("/analytics/top-merchants", NOVEMBER),
    ("/analytics/tags", NOVEMBER),
    ("/analytics/insights", NOVEMBER),
    ("/analytics/monthly-report", NOVEMBER),
    ("/analytics/month-comparison", {"month_a": 11, "year_a": 2026, "month_b": 10, "year_b": 2026}),
    ("/analytics/wrapped", {"year": 2026}),
    ("/analytics/resilience", NOVEMBER),
    ("/analytics/calendar", NOVEMBER),
    ("/analytics/cashflow-projection", {"days": 60}),
    ("/analytics/subscriptions", {}),
    ("/analytics/subscriptions", {"include_other": True}),
    ("/analytics/reste-a-vivre", {}),
    ("/analytics/patrimoine-allocation", {}),
    ("/month-review", NOVEMBER),
]


@pytest.fixture
def mine(client, db_session):
    groceries = category(db_session, "Courses")
    db_session.get(Category, groceries).monthly_limit = 1000  # /analytics/budget-alerts
    db_session.commit()
    account_id = account(client, "Moi")
    transaction(client, account_id, "2026-11-02", "Solde Initial", 1000)
    transaction(client, account_id, "2026-11-03", "Entree", 2000, "SALAIRE")
    transaction(client, account_id, "2026-11-04", "Sortie", 500, "LOYER", category_id=groceries)
    recurring(client, account_id, "SPOTIFY", 10, "2026-11-20")
    return account_id


def _add_third_party(client, db_session) -> int:
    """Comptes de Papa : tout ce qu'une requête globale pourrait compter par erreur."""
    groceries, subscription = category(db_session, "Courses"), category(db_session, "Abonnement")
    his = account(client, "Papa", held_for="Papa")
    savings = account(client, "Livret papa", "epargne", held_for="Papa")
    transaction(client, his, "2024-01-05", "Solde Initial", 7000)
    transaction(client, his, "2024-02-05", "Sortie", 60, "ANCIENNE")
    for day in ("2026-09-10", "2026-10-10", "2026-11-10"):
        transaction(client, his, day, "Sortie", 12, "JOURNAL", category_id=subscription)
    transaction(client, his, "2026-11-03", "Entree", 900, "RETRAITE")
    tag = client.post("/tags", json={"name": "santé"}).json()["id"]
    transaction(client, his, "2026-11-04", "Sortie", 252, "PHARMACIE", category_id=groceries, tag_ids=[tag])
    transaction(client, his, "2026-11-05", "Sortie", 12, "INCONNU", is_exceptional=True)
    transaction(client, his, "2026-11-06", "Sortie", 4000, "TRAVAUX")
    transaction(client, his, "2026-11-25", "Sortie", 800, "TRAVAUX")
    transaction(client, savings, "2026-11-05", "Interets", 40, "INTERETS")
    recurring(client, his, "EHPAD", 700, "2026-11-22")
    # Son virement vers son livret n'est pas de l'épargne mise de côté par moi
    out = transaction(client, his, "2026-11-07", "Sortie", 150, "VIR")
    into = transaction(client, savings, "2026-11-07", "Entree", 150, "VIR")
    assert client.post(f"/transactions/{out}/link/{into}", params={"type": "regular"}).status_code == 200
    securities = _securities_account(client, db_session, "CTO papa", held_for="Papa")
    _dividend(client, securities, 80.0)
    operation(client, securities, "2026-11-08", "versement", 500)
    return his


@pytest.mark.parametrize(("path", "params"), GLOBAL_READS, ids=lambda v: v if isinstance(v, str) else "-".join(map(str, v.values())))
def test_global_view_is_unchanged_by_a_third_party_account(client, db_session, mine, path, params):
    # Référentiel commun créé avant la première lecture : seules les données du tiers changent entre les deux
    category(db_session, "Abonnement")
    before = get(client, path, **params)

    _add_third_party(client, db_session)

    after = get(client, path, **params)
    assert after == before


def test_figures_are_mine_alone(client, db_session, mine):
    _add_third_party(client, db_session)

    figures = budget(client)
    history, month = kpi(client), series(client)
    flow = get(client, "/analytics/money-flow", **NOVEMBER)

    assert (figures["revenus_totaux"], figures["depenses_totales"], figures["interets_totaux"]) == (2000, 500, 0)
    assert (history["revenus"], history["depenses"], history["interets"], history["epargne"]) == (2000, 500, 0, 0)
    assert (month["income"], month["expense"]) == (2000, 500)
    assert (flow["income"], flow["variable_expenses"]["amount"]) == (2000, 500)
    assert sum(sankey_sides(client)[0].values()) == 2000
    assert get(client, "/analytics/monthly-report", **NOVEMBER)["net_worth_change"] == 1500
    totals = get(client, "/analytics/wrapped", year=2026)["totals"]
    assert (totals["income"], totals["real_expenses"], totals["net_worth_change"]) == (2000, 500, 1500)


def test_drill_down_of_a_category_matches_its_total(client, db_session, mine):
    """Le détail d'une catégorie du budget (`budget_scope`) liste les mêmes lignes que son total."""
    _add_third_party(client, db_session)
    scope = {"category_id": category(db_session, "Courses"), "type": "Sortie", "is_transfer": False, "budget_scope": True,
             "period": True, **NOVEMBER}

    assert get(client, "/transactions/total", **scope)["total"] == 500
    assert [row["merchant"] for row in get(client, "/transactions", **scope)] == ["LOYER"]


def test_transfer_from_a_third_party_account_is_not_money_i_set_aside(client, mine):
    his = account(client, "Papa", held_for="Papa")
    my_savings = account(client, "Livret A", "epargne")
    out = transaction(client, his, "2026-11-05", "Sortie", 300, "VIR")
    into = transaction(client, my_savings, "2026-11-05", "Entree", 300, "VIR")
    assert client.post(f"/transactions/{out}/link/{into}", params={"type": "regular"}).status_code == 200

    assert budget(client)["mis_de_cote"] == 0


def test_recurring_transfer_to_a_third_party_leaves_my_projected_balance(client, mine):
    """Un virement récurrent vers le compte de Papa sort de mon solde : il n'est pas neutre."""
    his = account(client, "Papa", held_for="Papa")
    recurring(client, mine, "AIDE PAPA", 200, "2026-11-25", transfer_to_account_id=his)

    calendar = {d["date"]: d["balance"] for d in get(client, "/analytics/calendar", **NOVEMBER)["daily_balances"]}

    assert calendar["2026-11-30"] == 2500 - 10 - 200
    assert get(client, "/analytics/cashflow-projection", days=14)["projected_balance"] == 2500 - 10 - 200


def test_view_of_the_third_party_account_still_works(client, db_session, mine):
    his = _add_third_party(client, db_session)
    expenses = 252 + 12 + 12 + 4000
    view = {"account_id": his}

    figures = budget(client, **view)
    assert (figures["revenus_totaux"], figures["depenses_totales"]) == (900, expenses)
    history, month = kpi(client, **view), series(client, **view)
    assert (history["revenus"], history["depenses"]) == (900, expenses)
    assert (month["income"], month["expense"]) == (900, expenses)
    assert get(client, "/analytics/money-flow", **NOVEMBER, **view)["income"] == 900
    assert sankey_sides(client, **view)[0]["Autres Revenus"] == 900
    assert get(client, "/analytics/expenses-by-category", **NOVEMBER, **view)["total"] == expenses
    assert get(client, "/analytics/top-merchants", **NOVEMBER, **view)["items"][0]["merchant"] == "TRAVAUX"
    assert {e["name"] for e in get(client, "/analytics/calendar", **NOVEMBER, **view)["events"]} >= {"RETRAITE", "EHPAD"}
    projection = get(client, "/analytics/cashflow-projection", days=14, **view)
    assert {e["name"] for e in projection["events"]} == {"TRAVAUX", "EHPAD"}
    assert [s["name"] for s in get(client, "/analytics/subscriptions", **view)["subscriptions"]] == ["EHPAD"]  # JOURNAL, repéré : jamais une question sur le compte d'un tiers


def test_view_of_a_third_party_savings_account_keeps_its_balance(client):
    savings = account(client, "Livret papa", "epargne", held_for="Papa")
    transaction(client, savings, "2026-11-02", "Solde Initial", 400)
    transaction(client, savings, "2026-11-05", "Interets", 40, "INTERETS")

    assert budget(client, account_id=savings)["solde_actuel"] == 440
    assert kpi(client, account_id=savings)["epargne"] == 440
