"""Acheter ou louer : cas chiffrés vérifiés à la main (rendement 0 sauf mention, un mois = 1/12 d'année).

Par défaut tous les frais sont à 0 : seuls les paramètres du cas sont posés.
"""
import pytest

from app.domain.buy_or_rent import BuyOrRentInputs, compare_buy_or_rent


def run(**kwargs):
    base = {
        "price": 100_000, "down_payment": 100_000, "notary_pct": 0, "loan_rate_pct": 0, "loan_years": 10,
        "property_tax_yearly": 0, "charges_monthly": 0, "maintenance_pct": 0, "price_growth_pct": 0,
        "monthly_rent": 0, "rent_growth_pct": 0, "return_pct": 0, "tax_pct": 0, "selling_cost_pct": 0,
        "horizon_years": 10,
    }
    base.update(kwargs)
    return compare_buy_or_rent(BuyOrRentInputs(**base))


def test_cash_purchase_versus_rent_without_return():
    # Achat comptant sans frais : 100 000 € de bien. Locataire : 100 000 € placés à 0 %, loyer 500 €/mois
    # pendant 120 mois = 60 000 € → 40 000 € restants.
    res = run(monthly_rent=500)
    assert res.final_buy == 100_000
    assert res.final_rent == 40_000
    assert res.difference == 60_000
    assert res.winner == "buy"
    assert res.advantage == 60_000


def test_loan_equal_to_rent_starts_level_and_buyer_ends_with_the_house():
    # 150 000 € de bien, 30 000 € d'apport, prêt de 120 000 € à 0 % sur 10 ans = 1 000 €/mois = loyer.
    res = run(price=150_000, down_payment=30_000, monthly_rent=1_000)
    assert res.loan_amount == 120_000
    assert res.monthly_payment == 1_000
    assert res.initial_capital == 30_000
    assert res.points[0].buy == 30_000  # 150 000 − 120 000 de dette
    assert res.points[0].rent == 30_000
    assert res.final_buy == 150_000
    assert res.final_rent == 30_000


def test_notary_fees_are_paid_in_cash_on_top_of_the_down_payment():
    res = run(price=100_000, down_payment=20_000, notary_pct=8, loan_years=20)
    assert res.initial_capital == 28_000
    assert res.loan_amount == 80_000


def test_price_growth_compounds_monthly_to_the_annual_rate():
    res = run(price_growth_pct=10, horizon_years=2)
    assert res.final_buy == pytest.approx(121_000, abs=0.01)  # 100 000 × 1,1²
    assert res.final_rent == 100_000


def test_rent_grows_once_a_year():
    res = run(monthly_rent=1_000, rent_growth_pct=10, horizon_years=2)
    # 12 × 1 000 + 12 × 1 100 = 25 200 € de loyers
    assert res.final_rent == 100_000 - 25_200


def test_owner_running_costs_are_saved_by_the_renter():
    # Taxe foncière 1 200 €/an (100 €/mois) + charges 100 €/mois + entretien 1 % du prix par an (100 €/mois)
    res = run(price=120_000, down_payment=120_000, property_tax_yearly=1_200, charges_monthly=100,
              maintenance_pct=1, horizon_years=1)
    assert res.owner_monthly_cost == 300
    assert res.final_rent == 120_000 + 12 * 300


def test_return_and_tax_on_the_renter_capital():
    res = run(return_pct=21, tax_pct=30, horizon_years=2)
    # 100 000 × 1,21² = 146 410, plus-value 46 410, impôt 13 923
    assert res.final_rent == pytest.approx(132_487, abs=0.01)


def test_selling_costs_reduce_the_buyer_wealth():
    res = run(selling_cost_pct=5)
    assert res.final_buy == 95_000


def test_remaining_debt_is_deducted_when_loan_outlasts_the_horizon():
    # Prêt 120 000 € sur 20 ans à 0 % (500 €/mois), horizon 10 ans : 60 000 € déjà remboursés, 60 000 € dus
    res = run(price=150_000, down_payment=30_000, loan_years=20, horizon_years=10, monthly_rent=500)
    assert res.final_buy == 150_000 - 60_000
    assert res.final_rent == 30_000


def test_break_even_is_the_first_year_the_buyer_stays_ahead():
    # Frais de notaire de 10 % : le locataire démarre devant ; la maison prend 5 %/an et le loyer (600 €/mois)
    # est économisé en totalité (achat comptant) : l'acheteur finit par passer devant et y reste.
    res = run(notary_pct=10, price_growth_pct=5, monthly_rent=600, horizon_years=20)
    assert res.points[0].buy < res.points[0].rent
    year = res.break_even_years
    assert year is not None
    assert 0 < year <= 20
    assert all(p.buy >= p.rent for p in res.points[year:])
    assert res.points[year - 1].buy < res.points[year - 1].rent


def test_break_even_none_when_buying_never_catches_up():
    res = run(price_growth_pct=-5, monthly_rent=100, horizon_years=10)
    assert res.winner == "rent"
    assert res.break_even_years is None


def test_series_has_one_point_per_year_including_year_zero():
    res = run(horizon_years=7)
    assert [p.year for p in res.points] == list(range(8))
    assert res.points[-1].buy == res.final_buy


@pytest.mark.parametrize("overrides", [{"down_payment": 100_001}, {"horizon_years": 0}, {"price": 0}])
def test_invalid_inputs_are_rejected(overrides):
    with pytest.raises(ValueError, match="invalid"):
        run(**overrides)
