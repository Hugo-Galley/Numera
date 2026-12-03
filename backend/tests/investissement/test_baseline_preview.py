"""`POST /holdings/baseline/preview` : valeur EUR estimée de l'inventaire Point Zéro en cours de saisie,
calculée par le backend (rien n'est enregistré)."""
import pytest

from app.models.portfolio_holding import PortfolioHolding


@pytest.fixture()
def rates(monkeypatch):
    import app.services.investissement.holdings.inventory as inventory

    async def fake_rates(base="EUR"):
        return {"EUR": 1.0, "USD": 1.25}

    monkeypatch.setattr(inventory, "get_exchange_rates", fake_rates)


def test_preview_totals_lines_in_eur_without_saving(client, db_session, rates):
    body = {"holdings": [
        {"ticker": "CW8.PA", "quantity": 10, "current_price_eur": 52.5, "buy_price_avg": 40, "currency": "EUR"},
        {"ticker": "AAPL", "quantity": 3, "buy_price_avg": 100, "currency": "USD"},   # sans cours : PRU converti
        {"ticker": "XYZ", "quantity": 2, "currency": "EUR"},                           # rien : 0
    ]}

    resp = client.post("/holdings/baseline/preview", json=body)

    assert resp.status_code == 200
    data = resp.json()
    # 525 + 240 + 0 = 765 €
    assert data["total_eur"] == 765.0
    assert [(line["ticker"], line["value_eur"], line["source"]) for line in data["lines"]] == [
        ("CW8.PA", 525.0, "price"), ("AAPL", 240.0, "cost"), ("XYZ", 0.0, "none"),
    ]
    assert db_session.query(PortfolioHolding).count() == 0
