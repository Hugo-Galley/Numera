"""Renommer une catégorie à rôle ne change aucun montant : les calculs lisent `Category.role`, jamais le nom."""
from typing import Any

from app.models.category import Category
from tests.api_data import account, get, operation, recurring, transaction

RENAMES = {"Epargne": "Épargne", "Investissement": "Bourse", "Abonnement": "Abonnements", "Salaire": "Paie",
           "Dividendes": "Coupons", "Remboursement (recu)": "Rendu par un ami"}
MONTH = {"month": 11, "year": 2026}


def _setup(client) -> int:
    main = account(client)
    livret, pea = account(client, "Livret", "epargne"), account(client, "PEA", "investissement")
    ids = {name: client.post("/categories", json={"name": name, "type": "revenu" if name in ("Salaire", "Dividendes") else "depense"}).json()["id"]
           for name in [*RENAMES, "Nourriture"]}
    for month in (10, 11):
        day = f"2026-{month}-05"
        transaction(client, main, day, "Entree", 2000, "ACME", category_id=ids["Salaire"])
        transaction(client, main, day, "Sortie", 100 + month, "Livret", category_id=ids["Epargne"])
        transaction(client, main, day, "Sortie", 50 + month, "Courtier", category_id=ids["Investissement"])
        transaction(client, main, day, "Sortie", 15, "Streaming", category_id=ids["Abonnement"])
        transaction(client, main, day, "Sortie", 300 + month, "Marché", category_id=ids["Nourriture"])
        transaction(client, livret, day, "Entree", 7, "Coupon", category_id=ids["Dividendes"])
        transaction(client, pea, day, "Entree", 9, "Coupon", category_id=ids["Dividendes"])
        transaction(client, main, day, "Entree", 40, "Ami", category_id=ids["Remboursement (recu)"])
    operation(client, pea, "2026-11-06", "versement", 80)
    recurring(client, main, "Plan mensuel", 60, "2026-10-05", category_id=ids["Investissement"])
    recurring(client, main, "Streaming", 15, "2026-10-05", category_id=ids["Abonnement"])
    return main


def _figures(client, main: int) -> dict[str, Any]:
    found: dict[str, Any] = {}
    for scope, params in (("global", {}), ("compte", {"account_id": main})):
        for route in ("budget", "sankey", "money-flow", "expenses-by-category", "monthly-report", "budget-alerts", "insights"):
            found[f"{route} {scope}"] = get(client, f"/analytics/{route}", **MONTH, **params)
        found[f"kpi {scope}"] = get(client, "/analytics/kpi-history", months_count=12, **params)
        found[f"subscriptions {scope}"] = get(client, "/analytics/subscriptions", include_other=True, **params)
    found["wrapped"] = get(client, "/analytics/wrapped", year=2026)
    found["account-flow"] = get(client, "/analytics/account-flow-summary", account_id=main)
    found["top-merchants"] = get(client, "/analytics/top-merchants", **MONTH)
    found["actions"] = get(client, "/analytics/actions")
    found["investments"] = get(client, "/analytics/investments")
    return found


def _with_old_names(value: Any) -> Any:
    """Les réponses après renommage, aux anciens noms : il ne doit rester aucune autre différence."""
    if isinstance(value, dict):
        return {key: _with_old_names(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_with_old_names(item) for item in value]
    if isinstance(value, str):
        for old, new in RENAMES.items():
            value = value.replace(new, old)
    return value


def test_renaming_role_categories_changes_no_amount(client, db_session, frozen_clock):
    frozen_clock.move_to("2026-11-20 10:00:00")
    main = _setup(client)
    before = _figures(client, main)
    # Le jeu de données exerce bien les rôles : sans eux, tout serait compté en dépense
    assert before["budget global"]["depenses_reelles"] == 326.0
    assert before["budget global"]["interets_totaux"] == 7.0

    for category in db_session.query(Category).all():
        if category.name in RENAMES:
            response = client.patch(f"/categories/{category.id}", json={"name": RENAMES[category.name]})
            assert response.status_code == 200
    after = _figures(client, main)

    assert "Bourse" in str(after)
    for name, expected in before.items():
        assert _with_old_names(after[name]) == _with_old_names(expected), name  # le nœud fixe « Épargne » du Sankey aussi
