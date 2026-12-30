"""Impôt par défaut des simulateurs : PFU sur les plus-values de l'année en cours (`tax_rules.py`), jamais un 30 % en dur."""
import pytest

from app.domain.tax_rules import rules_for
from app.services.investissement.tax_figures import default_gains_tax_pct

pytestmark = pytest.mark.usefixtures("frozen_clock")  # 2026


def test_default_tax_is_the_flat_tax_of_the_year(db_session):
    assert default_gains_tax_pct(db_session, 2026) == 31.4
    assert default_gains_tax_pct(db_session, 2025) == round(rules_for(2025).pfu_rate_gains * 100, 2)


def _buy_or_rent(client, **params):
    resp = client.get("/analytics/buy-or-rent", params={"price": 250000, "down_payment": 50000, "monthly_rent": 900, **params})
    assert resp.status_code == 200, resp.text
    return resp.json()


def _prepay_or_invest(client, **params):
    loan = client.post("/loans", json={"name": "Auto", "principal": 10000, "annual_rate_pct": 3.6, "duration_months": 24, "start_date": "2026-12-01"})
    resp = client.get(f"/loans/{loan.json()['id']}/prepay-or-invest", params={"amount": 1000, **params})
    assert resp.status_code == 200, resp.text
    return resp.json()


@pytest.mark.parametrize("simulate", [_buy_or_rent, _prepay_or_invest])
def test_simulator_uses_the_flat_tax_unless_told_otherwise(client, simulate):
    default = simulate(client)

    assert default["assumptions"]["tax_pct"] == 31.4
    assert default["points"] == simulate(client, tax_pct=31.4)["points"]
    assert simulate(client, tax_pct=0)["assumptions"]["tax_pct"] == 0
