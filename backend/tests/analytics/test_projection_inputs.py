"""Entrées de la prévision, de FIRE et de la résilience : patrimoine net des crédits, mois budgétaires complets."""
from datetime import datetime

import pytest

from app.domain.projections import fire_points, months_to_target, project_wealth

pytestmark = pytest.mark.usefixtures("frozen_clock")  # 16 novembre 2026


def _post(client, path, **payload):
    resp = client.post(path, json=payload)
    assert resp.status_code in (200, 201), resp.text
    return resp.json()


def _get(client, path, **params):
    resp = client.get(path, params=params)
    assert resp.status_code == 200, resp.text
    return resp.json()


def _tx(client, account_id, date, type_, amount, merchant="X"):
    _post(client, "/transactions", account_id=account_id, date=f"{date}T00:00:00", type=type_, amount=amount, merchant=merchant)


# ── Patrimoine net ────────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def indebted(client):
    """Livret 20 000 €, crédit de 10 000 € pas encore entamé : 10 000 € net."""
    account_id = _post(client, "/accounts", name="Livret", type="epargne", currency="EUR")["id"]
    _tx(client, account_id, "2026-11-01", "Solde Initial", 20000)
    _post(client, "/loans", name="Auto", principal=10000, annual_rate_pct=3.6, duration_months=24, start_date="2026-12-01")


def test_forecast_and_fire_start_from_the_net_wealth(client, indebted):
    net = _get(client, "/analytics/budget", month=11, year=2026)["patrimoine_net_total"]

    forecast = _get(client, "/analytics/wealth-forecast")

    assert net == 10000
    assert (forecast["current_wealth"], forecast["total_debts"]) == (net, 10000)
    assert _get(client, "/analytics/fire")["current_wealth"] == net


def test_return_applies_to_the_assets_not_to_the_net_wealth(client, indebted):
    """5 % sur les 20 000 € placés, crédit constant : 11 000 € net après un an (et non 10 500 €)."""
    forecast = _get(client, "/analytics/wealth-forecast", years=1, savings_return_pct=5)

    assert forecast["annual_return_pct"] == 5
    assert forecast["final_base"] == pytest.approx(11000, abs=0.01)


def test_fire_progress_is_never_negative(client):
    _post(client, "/loans", name="Maison", principal=100000, annual_rate_pct=3, duration_months=240, start_date="2026-12-01")

    fire = _get(client, "/analytics/fire", annual_expenses=20000)

    assert (fire["current_wealth"], fire["progress_pct"]) == (-100000, 0)


def test_debts_do_not_grow_with_the_return():
    assert project_wealth(-100.0, 0.0, 0.01, 1, debts=100.0) == [-100.0, -100.0]
    assert months_to_target(0.0, 0.0, 0.1, 10.0, debts=100.0) == 1  # 100 d'actifs à 10 % : +10 dès le premier mois
    assert fire_points(0.0, 0.0, 0.0, 100.0, 1.0, 2026, debts=100.0)[-1].wealth == 0


# ── Mois de paie ──────────────────────────────────────────────────────────────────────────────────

@pytest.fixture
def pay_month(client, frozen_clock):
    """26 novembre, paie du 25 reçue : la période en cours est « décembre ». Octobre dépense 2000, novembre 1000."""
    account_id = _post(client, "/accounts", name="Courant", type="courant", currency="EUR")["id"]
    tickets = _post(client, "/accounts", name="Swile", type="courant", currency="EUR")["id"]
    _post(client, "/salary/config", salary_account_id=account_id, ticket_account_id=tickets, net_salary=3000,
          ticket_employee_share=4.2, ticket_value=10.5)
    for date in ("2026-09-25", "2026-10-25"):
        _tx(client, account_id, date, "Entree", 3000, "Salaire")
    _tx(client, account_id, "2026-10-10", "Sortie", 2000, "OCT")
    _tx(client, account_id, "2026-11-10", "Sortie", 1000, "NOV")
    frozen_clock.move_to(datetime(2026, 11, 26, 10))
    _tx(client, account_id, "2026-11-25", "Entree", 3000, "Salaire")
    assert _get(client, "/analytics/budget-period")["current"] == {"year": 2026, "month": 12}


def test_forecast_averages_complete_budget_months(client, pay_month):
    """Octobre (+1000) et novembre (+2000) sont complets ; décembre, ouvert hier par la paie, ne l'est pas."""
    forecast = _get(client, "/analytics/wealth-forecast")

    assert [m["label"] for m in forecast["savings_months"]] == ["10/2026", "11/2026"]
    assert forecast["avg_monthly_savings"] == 1500


def test_fire_annual_expenses_use_complete_budget_months(client, pay_month):
    fire = _get(client, "/analytics/fire")

    assert (fire["annual_expenses"], fire["target"]) == (18000, 450000)


@pytest.mark.parametrize("month", [11, 12])
def test_resilience_uses_complete_budget_months(client, pay_month, month):
    resilience = _get(client, "/analytics/resilience", month=month, year=2026)

    assert (resilience["avg_monthly_real_expenses"], resilience["months_used"]) == (1500, 2)


def test_tax_advice_reads_the_resilience_of_the_current_budget_month(client, pay_month, monkeypatch):
    from app.services.investissement import tax

    asked = []

    async def resilience(db, year, month):
        asked.append((year, month))
        return {"months": 3.0}

    monkeypatch.setattr(tax, "compute_resilience", resilience)

    assert _get(client, "/tax/overview")["precaution_months"] == 3
    assert asked == [(2026, 12)]
