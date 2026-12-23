"""Passage d'un abonnement mensuel à l'annuel : économie et verdict (calcul pur)."""
import pytest

from app.domain.annual_switch import simulate_annual_switch


def test_annual_cheaper_than_twelve_months_is_worth_it() -> None:
    sim = simulate_annual_switch(monthly_amount=12.99, annual_amount=129.99)

    assert sim.current_annual_cost == pytest.approx(155.88)
    assert sim.annual_monthly_equivalent == pytest.approx(10.83)
    assert sim.annual_saving == pytest.approx(25.89)
    assert sim.first_year_saving == pytest.approx(25.89)
    assert sim.saving_pct == pytest.approx(16.6)
    assert sim.free_months == pytest.approx(2.0)
    assert sim.verdict == "worth_it"


def test_remaining_amount_reduces_first_year_saving_only() -> None:
    sim = simulate_annual_switch(monthly_amount=10.0, annual_amount=100.0, remaining_amount=15.0)

    assert sim.annual_saving == pytest.approx(20.0)
    assert sim.first_year_cost == pytest.approx(115.0)
    assert sim.first_year_saving == pytest.approx(5.0)
    assert sim.verdict == "worth_it"


def test_saving_eaten_by_remaining_amount_pays_off_from_second_year() -> None:
    sim = simulate_annual_switch(monthly_amount=10.0, annual_amount=100.0, remaining_amount=30.0)

    assert sim.first_year_saving == pytest.approx(-10.0)
    assert sim.verdict == "worth_it_later"


def test_annual_dearer_than_twelve_months_is_a_loss() -> None:
    sim = simulate_annual_switch(monthly_amount=8.0, annual_amount=100.0)

    assert sim.annual_saving == pytest.approx(-4.0)
    assert sim.saving_pct == pytest.approx(-4.2)
    assert sim.verdict == "not_worth_it"


def test_same_price_is_neutral() -> None:
    sim = simulate_annual_switch(monthly_amount=10.0, annual_amount=120.0)

    assert sim.annual_saving == 0.0
    assert sim.verdict == "neutral"


def test_excluded_months_are_not_billed() -> None:
    """10 € sauf juillet et août = 100 € par an : un annuel à 110 € fait perdre 10 €."""
    sim = simulate_annual_switch(monthly_amount=10.0, annual_amount=110.0, billed_months=10)

    assert (sim.current_annual_cost, sim.annual_saving, sim.verdict) == (100.0, -10.0, "not_worth_it")
    assert (sim.saving_pct, sim.free_months) == (-10.0, -1.0)


def test_subscription_never_billed_costs_nothing() -> None:
    sim = simulate_annual_switch(monthly_amount=10.0, annual_amount=100.0, billed_months=0)

    assert (sim.current_annual_cost, sim.saving_pct, sim.verdict) == (0.0, 0.0, "not_worth_it")
