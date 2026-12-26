"""Coût mensuel et annuel d'une récurrence en EUR."""
import pytest

from app.domain.subscriptions import recurring_costs


def test_recurring_costs_by_frequency_in_eur():
    assert recurring_costs(10.0, "monthly") == (10.0, 120.0)
    assert recurring_costs(120.0, "yearly") == pytest.approx((10.0, 120.0))
    assert recurring_costs(20.0, "monthly") == pytest.approx((20.0, 240.0))


def test_unknown_frequency_costs_nothing():
    assert recurring_costs(10.0, "fortnightly") == (0.0, 0.0)


@pytest.mark.parametrize("category", [
    "Assurances", "assurance auto", "Mutuelle", "Santé", "SANTE", "Logement", "Loyer", "Charges copro",
    "Énergie", "Electricité", "Gaz", "Eau", "Téléphonie", "Mobile", "Internet", "Box internet",
    "Crédit immobilier", "Prêt auto", "Emprunt",
])
def test_essential_categories_by_default(category):
    from app.domain.subscriptions import default_is_essential

    assert default_is_essential(category) is True


@pytest.mark.parametrize("category", [None, "", "Abonnement", "Sortie", "Sport", "Shopping", "Nourriture", "Voyages",
                                      "Interprète", "Chargeur"])
def test_other_categories_are_not_essential_by_default(category):
    from app.domain.subscriptions import default_is_essential

    assert default_is_essential(category) is False


def test_manual_choice_wins_over_category():
    from app.domain.subscriptions import effective_essential

    assert effective_essential(None, "Assurances") == (True, "auto")
    assert effective_essential(None, "Abonnement") == (False, "auto")
    assert effective_essential(False, "Assurances") == (False, "manual")
    assert effective_essential(True, "Abonnement") == (True, "manual")


def test_reste_a_vivre_deducts_essential_or_all_charges():
    from app.domain.subscriptions import RecurringLine, reste_a_vivre

    lines = [
        RecurringLine(flow_type="Entree", kind="other", in_kind_total=True, is_essential=False, monthly_cost=2000.0),
        RecurringLine(flow_type="Interets", kind="other", in_kind_total=True, is_essential=False, monthly_cost=10.0),
        RecurringLine(flow_type="Sortie", kind="subscriptions", in_kind_total=True, is_essential=True, monthly_cost=800.0),
        RecurringLine(flow_type="Sortie", kind="subscriptions", in_kind_total=True, is_essential=False, monthly_cost=50.0),
        # hors calcul : en pause / non prélevée, épargne, investissement, flux titres
        RecurringLine(flow_type="Sortie", kind="subscriptions", in_kind_total=False, is_essential=True, monthly_cost=99.0),
        RecurringLine(flow_type="Entree", kind="other", in_kind_total=False, is_essential=False, monthly_cost=500.0),
        RecurringLine(flow_type="Sortie", kind="investments", in_kind_total=True, is_essential=False, monthly_cost=300.0),
        RecurringLine(flow_type="achat", kind="other", in_kind_total=True, is_essential=False, monthly_cost=100.0),
    ]
    result = reste_a_vivre(lines)
    assert result.revenus_recurrents == 2010.0
    assert result.charges_essentielles == 800.0
    assert result.charges_non_essentielles == 50.0
    assert result.reste_a_vivre_essentiel == 1210.0
    assert result.reste_a_vivre_total == 1160.0


@pytest.mark.parametrize(("frequency", "monthly", "annual"), [
    ("daily", 304.17, 3650), ("weekly", 43.33, 520), ("quarterly", 3.33, 40), ("yearly", 0.83, 10)])
def test_monthly_cost_is_a_twelfth_of_the_annual_cost(frequency, monthly, annual):
    assert tuple(round(cost, 2) for cost in recurring_costs(10.0, frequency)) == (monthly, annual)


def test_excluded_months_cost_nothing():
    monthly, annual = recurring_costs(10.0, "monthly", {7, 8})
    assert (round(monthly, 2), annual) == (8.33, 100.0)


@pytest.mark.parametrize(("chosen", "category", "flow", "transfer", "expected"), [
    (None, "Abonnement", "Sortie", False, ("subscriptions", "auto")),
    (None, None, "versement", False, ("other", "auto")),
    (None, "Epargne", "Sortie", False, ("investments", "auto")),
    ("other", "Logement", "Sortie", False, ("other", "manual")),
    ("investments", None, "versement", False, ("investments", "manual")),
    ("subscriptions", "Epargne", "Sortie", False, ("subscriptions", "manual")),
    # choix devenu incohérent (virement, entrée) : jamais un abonnement
    ("subscriptions", None, "Sortie", True, ("investments", "auto")),
    ("subscriptions", None, "Entree", False, ("other", "auto")),
])
def test_chosen_kind_wins_over_deduction(chosen, category, flow, transfer, expected):
    from app.domain.subscriptions import resolve_kind

    assert resolve_kind(chosen, category, flow, transfer) == expected


def test_expense_moved_to_other_is_still_a_charge():
    from app.domain.subscriptions import RecurringLine, reste_a_vivre

    result = reste_a_vivre([
        RecurringLine(flow_type="Entree", kind="other", in_kind_total=True, is_essential=False, monthly_cost=2000.0),
        RecurringLine(flow_type="Sortie", kind="other", in_kind_total=True, is_essential=True, monthly_cost=800.0),
    ])
    assert (result.revenus_recurrents, result.charges_essentielles, result.reste_a_vivre_total) == (2000.0, 800.0, 1200.0)
