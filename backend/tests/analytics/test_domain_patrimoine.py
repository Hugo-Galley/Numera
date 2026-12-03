"""Calculs purs du patrimoine : part fonds euros / UC d'une assurance-vie, sous-totaux par type et par établissement."""
from types import SimpleNamespace

from app.domain.investments import life_insurance_split, patrimoine_items


def _acc(id_, type_, institution=None, euros=None, uc=None, name=None):
    return SimpleNamespace(
        id=id_, name=name or f"Compte {id_}", type=type_, currency="EUR", institution=institution, logo=None,
        fonds_euros_pct=euros, fonds_investis_pct=uc,
    )


def _val(eur):
    return SimpleNamespace(value=eur, value_eur=eur)


def test_life_insurance_split_follows_the_contract_percentages():
    assert life_insurance_split(1000.0, 60.0, 40.0) == (600.0, 400.0)


def test_life_insurance_split_without_percentages_is_all_euro_fund():
    # Sans répartition saisie, tout est en fonds euros (même règle que le patrimoine)
    assert life_insurance_split(1000.0, None, None) == (1000.0, 0.0)


def test_patrimoine_totals_by_type_include_life_insurance_split():
    accounts = [
        _acc(1, "courant", "BRED"),
        _acc(2, "epargne", "SG"),
        _acc(3, "investissement"),
        _acc(4, "assurance_vie", "BRED", euros=60.0, uc=40.0),
        _acc(5, "credit", "BRED"),
    ]
    values = {1: _val(1500.0), 2: _val(5000.0), 3: _val(3500.0), 4: _val(1000.0), 5: _val(-20000.0)}

    result = patrimoine_items(accounts, values)

    # 11 000 € d'actifs : 1 500 courant, 5 000 + 600 épargne, 3 500 + 400 investissement ; le crédit est hors camembert
    assert result["by_type"] == [
        {"type": "courant", "total_eur": 1500.0, "percentage": 13.64},
        {"type": "epargne", "total_eur": 5600.0, "percentage": 50.91},
        {"type": "investissement", "total_eur": 3900.0, "percentage": 35.45},
    ]


def test_patrimoine_totals_by_institution_trim_names_and_group_unknown():
    accounts = [
        _acc(1, "courant", "BRED"),
        _acc(2, "epargne", " BRED "),
        _acc(3, "investissement", None),
        _acc(4, "epargne", ""),
        _acc(5, "courant", "SG"),
    ]
    values = {1: _val(100.0), 2: _val(300.0), 3: _val(50.0), 4: _val(25.0), 5: _val(525.0)}

    result = patrimoine_items(accounts, values)

    # Total 1 000 € ; « BRED » et « BRED » espacé ne font qu'un, sans établissement → None ; tri décroissant
    assert result["by_institution"] == [
        {"institution": "SG", "total_eur": 525.0, "percentage": 52.5},
        {"institution": "BRED", "total_eur": 400.0, "percentage": 40.0},
        {"institution": None, "total_eur": 75.0, "percentage": 7.5},
    ]


def test_patrimoine_keeps_unknown_types_after_the_known_ones():
    accounts = [_acc(1, "ancien"), _acc(2, "courant")]
    result = patrimoine_items(accounts, {1: _val(10.0), 2: _val(30.0)})
    assert [g["type"] for g in result["by_type"]] == ["courant", "ancien"]


def test_patrimoine_without_assets_has_zero_percentages():
    result = patrimoine_items([_acc(1, "courant")], {1: _val(0.0)})
    assert result["by_type"] == [{"type": "courant", "total_eur": 0.0, "percentage": 0.0}]
    assert result["by_institution"] == [{"institution": None, "total_eur": 0.0, "percentage": 0.0}]
