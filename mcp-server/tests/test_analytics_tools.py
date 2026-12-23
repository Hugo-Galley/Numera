"""Outils analytics, projections et investissement : route et paramètres appelés, réponse JSON restituée telle quelle.

Ces outils relaient des KPI calculés par le backend : ils ne doivent ni recalculer ni perdre de champ."""
import os

os.environ.setdefault("MCP_API_TOKEN", "nmr_test")

import json

import pytest

PERIOD = {"current": {"year": 2026, "month": 6}}

# (module, outil, arguments, route attendue, paramètres attendus)
CASES = [
    ("analytics", "get_budget_summary", {}, "/analytics/budget", {"month": "6", "year": "2026"}),
    ("analytics", "get_budget_summary", {"month": 2, "year": 2025, "account_id": 4}, "/analytics/budget",
     {"month": "2", "year": "2025", "account_id": "4"}),
    ("analytics", "get_expenses_by_category", {"account_id": 4}, "/analytics/expenses-by-category",
     {"month": "6", "year": "2026", "account_id": "4"}),
    ("analytics", "get_expenses_by_category", {"month": 2, "year": 2025}, "/analytics/expenses-by-category",
     {"month": "2", "year": "2025"}),
    ("analytics", "get_top_merchants", {}, "/analytics/top-merchants", {"month": "6", "year": "2026", "limit": "10"}),
    ("analytics", "get_top_merchants", {"month": 3, "limit": 99}, "/analytics/top-merchants",
     {"month": "3", "year": "2026", "limit": "50"}),
    ("analytics", "get_subscriptions", {}, "/analytics/subscriptions", {}),
    ("analytics", "get_reste_a_vivre", {}, "/analytics/reste-a-vivre", {}),
    ("analytics", "get_insights", {}, "/analytics/insights", {"month": "6", "year": "2026"}),
    ("analytics", "get_monthly_report", {"month": 3}, "/analytics/monthly-report", {"month": "3", "year": "2026"}),
    ("analytics", "get_budget_period", {"year": 2026}, "/analytics/budget-period", {"year": "2026"}),
    ("analytics", "get_resilience", {}, "/analytics/resilience", {"month": "6", "year": "2026"}),
    ("analytics", "get_wrapped", {"year": 2025}, "/analytics/wrapped", {"year": "2025"}),
    ("projections", "get_kpi_history", {"months": 99}, "/analytics/kpi-history", {"months_count": "24"}),
    ("projections", "get_kpi_history", {"months": 0}, "/analytics/kpi-history", {"months_count": "1"}),
    ("projections", "get_cashflow_projection", {}, "/analytics/cashflow-projection", {"days": "91"}),
    ("projections", "get_cashflow_projection", {"months": 1}, "/analytics/cashflow-projection", {"days": "30"}),
    ("projections", "get_cashflow_projection", {"months": 99}, "/analytics/cashflow-projection", {"days": "365"}),
    ("projections", "get_cashflow_projection", {"months": 0}, "/analytics/cashflow-projection", {"days": "30"}),
    ("projections", "get_wealth_forecast", {"years": 5, "monthly_savings": 300.0}, "/analytics/wealth-forecast",
     {"years": "5", "extra_monthly": "0.0", "monthly_savings": "300.0"}),
    ("projections", "get_money_flow", {}, "/analytics/money-flow", {"month": "6", "year": "2026"}),
    ("projections", "get_money_flow", {"month": 6, "year": 2026}, "/analytics/money-flow", {"month": "6", "year": "2026"}),
    ("projections", "get_patrimoine_allocation", {}, "/analytics/patrimoine-allocation", {}),
    ("investissement", "get_portfolio", {}, "/analytics/portfolio", {}),
    ("investissement", "get_portfolio", {"account_id": 4}, "/analytics/portfolio/4", {}),
    ("investissement", "get_dividends", {"account_id": 4}, "/analytics/dividends", {"months": "24", "account_id": "4"}),
    ("investissement", "get_investments_summary", {"year": 2026}, "/analytics/investments", {"year": "2026"}),
    ("investissement", "get_investment_performance", {"account_id": 4}, "/analytics/investments/4", {}),
]


def _tool(module_name: str, name: str):
    import importlib

    return getattr(importlib.import_module(f"numera_mcp.tools.{module_name}"), name)


@pytest.mark.parametrize(("module", "name", "args", "path", "params"), CASES,
                         ids=[f"{c[1]}-{i}" for i, c in enumerate(CASES)])
def test_tool_calls_its_route_and_relays_the_payload(api_routes, module, name, args, path, params):
    payload = {"kpi": 1234.56, "libellé": "Épargne", "nested": {"items": [1, 2]}}
    api_routes.routes.update({"/analytics/budget-period": PERIOD, path: payload})

    text = _tool(module, name)(**args)

    assert (path, params) in api_routes.seen
    assert not text.startswith("❌"), text
    body = text[text.index("{"):]
    assert json.loads(body) == payload  # relayé sans perte ni recalcul


def test_budget_alerts_mark_each_category_by_ratio(api_routes):
    from numera_mcp.tools import analytics

    api_routes.routes.update({"/analytics/budget-period": PERIOD, "/analytics/budget-alerts": [
        {"category_name": "Courses", "monthly_spent": 450.0, "monthly_limit": 400.0, "monthly_ratio": 1.125},
        {"category_name": "Loisirs", "monthly_spent": 85.0, "monthly_limit": 100.0, "monthly_ratio": 0.85},
        {"category_name": "Transport", "monthly_spent": 20.0, "monthly_limit": 100.0, "monthly_ratio": 0.2},
    ]})

    lines = analytics.get_budget_alerts().splitlines()

    assert lines[2] == "  🔴 Courses : 450.00€ / 400.00€ (112%)"
    assert lines[3] == "  🟠 Loisirs : 85.00€ / 100.00€ (85%)"
    assert lines[4] == "  🟢 Transport : 20.00€ / 100.00€"


def test_budget_alerts_without_alert(api_routes):
    from numera_mcp.tools import analytics

    api_routes.routes.update({"/analytics/budget-period": PERIOD, "/analytics/budget-alerts": []})

    assert analytics.get_budget_alerts() == "✅ Aucune alerte budgétaire ! Tout est sous contrôle."
