"""Calculs purs de la comparaison de deux mois (page Comparaison) : écarts et variations par catégorie."""
from app.domain.reports import compare_categories, compare_values


def _cat(id_, name, total, color=None):
    return {"category": {"id": id_, "name": name, "icon": None, "color": color, "monthly_limit": None, "annual_limit": None},
            "total": total, "percentage": 0.0}


def test_compare_values_gives_gap_and_variation_against_period_b():
    # A = 1 250, B = 1 000 : +250 €, +25 % par rapport à B
    assert compare_values(1250.0, 1000.0) == {"diff": 250.0, "diff_pct": 25.0}
    # Variation par rapport à la valeur absolue de B (épargne négative)
    assert compare_values(-100.0, -200.0) == {"diff": 100.0, "diff_pct": 50.0}


def test_compare_values_without_base_has_no_variation():
    # Rien sur la période B : pas de % (le frontend affiche « nouveau » ou « — »)
    assert compare_values(80.0, 0.0) == {"diff": 80.0, "diff_pct": None}


def test_compare_categories_matches_both_periods_and_sorts_by_gap():
    a = [_cat(1, "Courses", 300.0, "#0f0"), _cat(2, "Loisirs", 50.0), _cat(None, "Sans catégorie", 20.0)]
    b = [_cat(1, "Courses", 250.0), _cat(3, "Santé", 40.0), _cat(None, "Sans catégorie", 20.0)]

    rows = compare_categories(a, b)

    assert [(r["category"]["name"], r["total_a"], r["total_b"], r["diff"], r["diff_pct"]) for r in rows] == [
        ("Courses", 300.0, 250.0, 50.0, 20.0),  # écart égal : ordre alphabétique
        ("Loisirs", 50.0, 0.0, 50.0, None),     # nouvelle en A
        ("Sans catégorie", 20.0, 20.0, 0.0, 0.0),
        ("Santé", 0.0, 40.0, -40.0, -100.0),    # disparue en A
    ]
    # La catégorie garde sa couleur de la période A, sinon celle de B
    assert rows[0]["category"]["color"] == "#0f0"
