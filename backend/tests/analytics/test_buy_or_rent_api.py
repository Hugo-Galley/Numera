import pytest

BASE = {"price": 250_000, "down_payment": 50_000, "monthly_rent": 900}


def test_buy_or_rent_returns_comparison_with_assumptions(client):
    res = client.get("/analytics/buy-or-rent", params=BASE)
    assert res.status_code == 200
    body = res.json()
    assert body["assumptions"]["notary_pct"] == 7.5  # défauts renvoyés avec le résultat
    assert body["assumptions"]["horizon_years"] == 20
    assert body["loan_amount"] == 200_000
    assert body["initial_capital"] == 68_750  # 50 000 + 7,5 % de 250 000
    assert len(body["points"]) == 21
    assert body["difference"] == pytest.approx(body["final_buy"] - body["final_rent"], abs=0.01)
    assert body["winner"] in ("buy", "rent")


def test_buy_or_rent_custom_assumptions_are_used(client):
    res = client.get("/analytics/buy-or-rent", params={**BASE, "horizon_years": 5, "return_pct": 0, "tax_pct": 0})
    body = res.json()
    assert len(body["points"]) == 6
    assert body["assumptions"]["return_pct"] == 0


def test_buy_or_rent_down_payment_above_price_is_422(client):
    res = client.get("/analytics/buy-or-rent", params={**BASE, "down_payment": 300_000})
    assert res.status_code == 422


@pytest.mark.parametrize("override", [{"price": 0}, {"tax_pct": 120}, {"loan_years": 0}, {"horizon_years": 99}])
def test_buy_or_rent_rejects_invalid_parameters(client, override):
    assert client.get("/analytics/buy-or-rent", params={**BASE, **override}).status_code == 422


def test_buy_or_rent_requires_price_down_payment_and_rent(client):
    assert client.get("/analytics/buy-or-rent", params={"price": 100_000}).status_code == 422
