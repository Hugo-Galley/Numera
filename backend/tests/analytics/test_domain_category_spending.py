"""Tableau des dépenses par catégorie (mois d'une année, total de chaque année) : calcul pur."""
from datetime import datetime
from types import SimpleNamespace

from app.domain.budget_period import Period, period_key
from app.domain.category_spending import default_year, spending_table

FOOD = SimpleNamespace(id=1, name="Courses")
FUN = SimpleNamespace(id=2, name="Loisirs")
GIFTS = SimpleNamespace(id=3, name="Cadeaux")
NONE = SimpleNamespace(id=None, name="Sans catégorie")


def _row(table, category):
    return next(r for r in table["items"] if r["category"] is category)


def test_months_and_years_of_each_category():
    amounts = {(1, "2025-12"): 90.0, (1, "2026-01"): 100.0, (1, "2026-02"): 200.0, (1, "2026-03"): 30.0, (2, "2026-02"): 70.0}
    table = spending_table(amounts, [FUN, FOOD], NONE, 2026, (2026, 3))

    assert table["years"] == [2025, 2026]
    assert [r["category"] for r in table["items"]] == [FOOD, FUN]  # plus grosse dépense de l'année d'abord
    food = _row(table, FOOD)
    # Un mois à venir n'a pas de montant : None, pas 0
    assert food["months"] == [100.0, 200.0, 30.0] + [None] * 9
    assert food["years"] == [90.0, 330.0]
    assert food["total"] == 330.0
    assert food["percentage"] == 82.5
    assert table["month_totals"] == [100.0, 270.0, 30.0] + [None] * 9
    assert table["year_totals"] == [90.0, 400.0]
    assert table["total"] == 400.0


def test_average_covers_finished_months_only():
    amounts = {(1, "2026-01"): 100.0, (1, "2026-02"): 200.0, (1, "2026-03"): 30.0}
    table = spending_table(amounts, [FOOD], NONE, 2026, (2026, 3))
    assert _row(table, FOOD)["monthly_average"] == 150.0  # mars, en cours, tirerait la moyenne vers le bas
    assert table["monthly_average"] == 150.0
    assert table["average_months"] == 2


def test_average_starts_at_the_first_tracked_month():
    """Suivi commencé en octobre : la moyenne ne compte pas neuf mois vides ; un mois sans dépense ensuite compte."""
    amounts = {(1, "2025-10"): 300.0, (2, "2025-12"): 60.0}
    table = spending_table(amounts, [FOOD, FUN], NONE, 2025, (2026, 3))
    assert table["average_months"] == 3
    assert _row(table, FOOD)["monthly_average"] == 100.0
    assert _row(table, FUN)["monthly_average"] == 20.0


def test_no_average_without_a_finished_month():
    table = spending_table({(1, "2026-01"): 40.0}, [FOOD], NONE, 2026, (2026, 1))
    assert _row(table, FOOD)["monthly_average"] is None
    assert table["monthly_average"] is None
    assert table["average_months"] == 0


def test_category_without_expense_is_listed_last_and_uncategorized_only_when_used():
    table = spending_table({(1, "2026-01"): 40.0}, [GIFTS, FOOD], NONE, 2026, (2026, 2))
    assert [r["category"] for r in table["items"]] == [FOOD, GIFTS]
    assert _row(table, GIFTS)["total"] == 0.0
    table = spending_table({(None, "2026-01"): 40.0}, [FOOD], NONE, 2026, (2026, 2))
    assert [r["category"] for r in table["items"]] == [NONE, FOOD]


def test_year_without_any_expense():
    table = spending_table({}, [FOOD], NONE, 2026, (2026, 2))
    assert table["years"] == [2026]
    assert table["total"] == 0.0
    assert _row(table, FOOD)["percentage"] == 0.0


def test_years_have_no_gap():
    table = spending_table({(1, "2023-05"): 10.0}, [FOOD], NONE, 2023, (2026, 2))
    assert table["years"] == [2023, 2024, 2025, 2026]
    assert _row(table, FOOD)["years"] == [10.0, 0.0, 0.0, 0.0]


def test_period_key_of_a_day():
    """Même mois que `bounds_in_periods` : le mois de paie qui contient le jour, sinon le mois civil."""
    periods = [Period(2026, 9, datetime(2026, 8, 25), datetime(2026, 9, 26)), Period(2026, 10, datetime(2026, 9, 26), datetime(2026, 10, 26))]
    days = ["2026-08-24", "2026-08-25", "2026-09-25", "2026-09-26", "2026-10-26"]
    assert [period_key(periods, day) for day in days] == ["2026-08", "2026-09", "2026-09", "2026-10", "2026-10"]
    assert period_key([], "2026-08-25") == "2026-08"


def test_default_year_is_the_last_one_with_a_finished_month():
    """En janvier (dès fin décembre en mois de paie), l'année en cours est presque vide : on ouvre la précédente."""
    amounts = {(1, "2026-05"): 10.0, (1, "2027-01"): 5.0}
    assert default_year(amounts, (2027, 1)) == 2026
    assert default_year(amounts, (2027, 2)) == 2027
    assert default_year({(1, "2027-01"): 5.0}, (2027, 1)) == 2027  # rien avant : année en cours
    assert default_year({}, (2027, 1)) == 2027


def test_overall_total_and_tracking_start():
    """`since` : début du suivi quand `amounts` n'en est qu'un extrait (recherche)."""
    amounts = {(1, "2025-12"): 90.0, (1, "2026-02"): 30.0}
    table = spending_table(amounts, [FOOD], NONE, 2026, (2026, 4), since="2024-05")
    assert _row(table, FOOD)["overall"] == 120.0
    assert table["overall_total"] == 120.0
    assert table["years"] == [2024, 2025, 2026]
    assert table["average_months"] == 3
