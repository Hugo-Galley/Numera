"""Lecture des chiffres officiels (fiches Service-Public, paramètres OpenFisca) : calcul pur, aucun appel réseau."""
from datetime import date

import pytest

from app.domain.tax_figures import SHEETS, Figure, apply_figures, openfisca_figures, sheet_figures
from app.domain.tax_rules import rules_for

LIVRET_A = """<?xml version="1.0"?><Publication><dc:date>modified 2026-08-01</dc:date>
<Paragraphe>Le montant maximum d'épargne inscrit sur le livret A est de <Valeur>22\u00a0950 €</Valeur>.</Paragraphe>
<Paragraphe>Pour les associations, le montant maximum d'épargne sur le livret A est de <Valeur>76 500 €</Valeur>.</Paragraphe>
<Paragraphe>Le taux d'intérêt annuel du livret A est de <Valeur>1,7 %</Valeur>.</Paragraphe></Publication>"""

LEVIES = """<Publication><dc:date>modified 2026-06-30</dc:date> Revenus fonciers TOTAL 17,2 % Revenus de placements
<Titre>Revenus de 2025</Titre> CSG 9,2 % TOTAL <Valeur>17,2 %</Valeur>
<Titre>Revenus de 2026</Titre> Cas général CSG 10,6 % TOTAL <Valeur>18,6 %</Valeur> Assurance vie TOTAL <Valeur>17,2 %</Valeur></Publication>"""


def _values(figures: dict[str, Figure]) -> dict[str, float]:
    return {key: figure.value for key, figure in figures.items()}


def test_livret_a_sheet_gives_the_individual_ceiling_and_the_rate_with_its_date():
    figures = sheet_figures("F2365", LIVRET_A, rules_for(2026))
    assert _values(figures) == {"livret_a_ceiling": 22_950.0, "livret_a_rate": pytest.approx(0.017)}
    assert figures["livret_a_ceiling"].published == "2026-08-01"
    assert figures["livret_a_ceiling"].url == "https://www.service-public.gouv.fr/particuliers/vosdroits/F2365"


def test_a_raised_ceiling_is_followed():
    figures = sheet_figures("F2365", LIVRET_A.replace("22\u00a0950", "30 000"), rules_for(2026))
    assert figures["livret_a_ceiling"].value == 30_000.0


def test_an_implausible_or_missing_figure_is_ignored():
    figures = sheet_figures("F2365", LIVRET_A.replace("22\u00a0950", "229 500").replace("1,7 %", "—"), rules_for(2026))
    assert figures == {}


def test_two_contradictory_values_are_ignored():
    text = LIVRET_A + "Le taux d'intérêt annuel du livret A est de 2,4 %"
    assert "livret_a_rate" not in sheet_figures("F2365", text, rules_for(2026))


def test_the_same_wording_for_another_threshold_does_not_hide_the_allowance():
    text = "4 600 € pour un célibataire 9 200 € pour un couple ... dispense sous 50 000 € pour un couple"
    assert _values(sheet_figures("F22414", text, rules_for(2026))) == {"av_allowance_single": 4_600.0, "av_allowance_couple": 9_200.0}


def test_social_levies_are_read_for_the_year_asked_never_for_another():
    assert _values(sheet_figures("F2329", LEVIES, rules_for(2026))) == {"social_levies_rate": pytest.approx(0.186)}
    # 2027 pas encore publié par la fiche : rien, plutôt que le taux de 2026
    assert sheet_figures("F2329", LEVIES, rules_for(2027)) == {}


def test_per_limits_follow_the_social_security_ceiling_of_the_previous_year():
    pass_values = {"2027-01-01": 48_900, "2026-01-01": 48_060, "2025-01-01": 47_100, "2024-01-01": 46_368}
    def limits(year: int) -> tuple[float, float]:
        figures = openfisca_figures({"pass": pass_values}, year)
        return figures["per_floor"].value, figures["per_ceiling"].value
    # Montants publiés par la DGFiP (notice 2041-GX, plafonds calculés sur les revenus 2024, 2025 et 2026)
    assert limits(2025) == (4_637.0, 37_094.0)
    assert limits(2026) == (4_710.0, 37_680.0)
    assert limits(2027) == (4_806.0, 38_448.0)


def test_per_limits_need_the_exact_year():
    assert openfisca_figures({"pass": {"2025-01-01": 47_100}}, 2027) == {}


def test_apply_figures_replaces_only_what_was_read():
    rules = apply_figures(rules_for(2026), {"livret_a_ceiling": 30_000.0, "social_levies_rate": 0.2, "income_tax_flat_rate": 0.13})
    assert rules.livret_a_ceiling == 30_000.0
    assert rules.ldds_ceiling == 12_000.0
    assert rules.pfu_rate_dividends == pytest.approx(0.33)
    assert rules.pfu_rate_gains == pytest.approx(0.33)


def test_levies_never_rewrite_2025_where_dividends_and_gains_differ():
    rules = apply_figures(rules_for(2025), {"social_levies_rate": 0.172})
    assert (rules.pfu_rate_dividends, rules.pfu_rate_gains) == (0.30, 0.314)


def test_unknown_stored_key_is_ignored():
    assert apply_figures(rules_for(2026), {"disparu": 1.0}) == rules_for(2026)


def test_every_figure_of_a_sheet_exists_in_the_rules():
    fields = set(vars(rules_for(2026)))
    for specs in SHEETS.values():
        assert {spec.key for spec in specs} - {"social_levies_rate"} <= fields


def test_2027_is_ready_before_the_new_year():
    rules = rules_for(date(2027, 1, 1).year)
    assert rules.year == 2027
    assert (rules.per_floor, rules.per_ceiling) == (4_806.0, 38_448.0)
    assert rules.pfu_rate_gains == pytest.approx(0.314)
