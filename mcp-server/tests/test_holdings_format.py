"""Tableau `list_holdings` : le prix moyen d'achat est dans la devise de la position, pas en EUR."""
import os

os.environ.setdefault("MCP_TRANSPORT", "streamable-http")
os.environ.setdefault("MCP_API_URL", "http://backend:8001")

import httpx

from numera_mcp.tools import investissement


def test_list_holdings_shows_buy_price_currency(monkeypatch):
    # Arrange : une position en USD dont le PRU est stocké en dollars
    holding = {
        "id": 16, "account_id": 4, "ticker": "ASML", "asset_name": "ASML", "quantity": 0.18599239,
        "buy_price_avg": 1656.5194, "currency": "USD", "current_price_eur": 1264.9968,
        "current_value_eur": 235.28, "total_invested_eur": 274.88, "gain_eur": -39.6, "gain_pct": -14.41,
    }
    monkeypatch.setattr(investissement.api, "get", lambda *a, **kw: httpx.Response(200, json=[holding]))

    # Act
    table = investissement.list_holdings(4)

    # Assert : la colonne porte la devise, sans laisser croire à un prix en EUR
    header = table.splitlines()[2]
    assert "px_achat_moy" in header and "devise" in header
    assert "USD" in table.splitlines()[4]


def test_list_reimbursement_claims_of_one_expense_uses_backend_total(monkeypatch):
    from numera_mcp.tools import budget_revue

    body = {"expense_id": 30, "amount": 90.0, "declared": 55.5, "undeclared": 34.5, "claims": [{"debtor": "Denis"}]}
    seen = []

    def fake_get(path, *a, **kw):
        seen.append(path)
        return httpx.Response(200, json=body)

    monkeypatch.setattr(budget_revue.api, "get", fake_get)
    text = budget_revue.list_reimbursement_claims(expense_id=30)

    assert seen == ["/reimbursements/expenses/30/claims"]
    assert "55.5 déclaré sur 90.0" in text


def test_list_holdings_shows_backend_weight(monkeypatch):
    holding = {"id": 1, "account_id": 4, "ticker": "CW8.PA", "asset_name": "MSCI World", "quantity": 2,
               "currency": "EUR", "current_value_eur": 1000.0, "weight_pct": 62.5}
    monkeypatch.setattr(investissement.api, "get", lambda *a, **kw: httpx.Response(200, json=[holding]))

    table = investissement.list_holdings()

    assert "poids_%" in table.splitlines()[2]
    assert "62.5" in table.splitlines()[4]
