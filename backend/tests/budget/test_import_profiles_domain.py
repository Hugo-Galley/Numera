"""Profils d'import : lecture déclarative, détection par en-têtes et traduction d'une ligne (calcul pur)."""
import pytest

from app.domain.import_profiles import apply_profile, detect_profile, profile_from_dict

BASE = {
    "id": "banque-test",
    "name": "Banque Test",
    "detect": {"headers": ["Date opération", "Libellé", "Débit", "Crédit"]},
    "columns": {"date": "Date opération", "merchant": ["Libellé", "Détail"], "debit": "Débit", "credit": "Crédit"},
}


def test_profile_from_dict_reads_every_field():
    profile = profile_from_dict({**BASE, "verified": True, "delimiter": ";", "skip_lines": 2,
                                 "filter": {"column": "État", "values": ["OK"]}})
    assert (profile.id, profile.name, profile.verified, profile.delimiter, profile.skip_lines) == (
        "banque-test", "Banque Test", True, ";", 2)


@pytest.mark.parametrize("broken", [
    {"id": ""},
    {"id": "Pas Valide"},                                   # identifiant : minuscules, chiffres, tirets
    {"detect": {"headers": []}},                            # rien pour reconnaître le fichier
    {"columns": {"date": "Date"}},                          # ni marchand ni montant
    {"columns": {"date": "D", "merchant": "L", "amount": "M", "debit": "X"}},  # montant et débit/crédit à la fois
    {"delimiter": "||"},
])
def test_profile_from_dict_rejects_incomplete_or_ambiguous_profiles(broken):
    with pytest.raises(ValueError, match=r"."):
        profile_from_dict({**BASE, **broken})


def test_apply_profile_debit_credit_become_a_signed_amount_and_merchant_falls_back():
    profile = profile_from_dict(BASE)
    out = apply_profile(profile, {"Date opération": "05/01/2026", "Libellé": "", "Détail": "PRLV EAU", "Débit": "12,30", "Crédit": "", "_line": "2"})
    assert out is not None
    assert (out["Date"], out["Commercant"], out["Montant"], out["_line"]) == ("05/01/2026", "PRLV EAU", "-12.3", "2")
    credit = apply_profile(profile, {"Date opération": "06/01/2026", "Libellé": "VIR", "Débit": "", "Crédit": "1 000,00", "_line": "3"})
    assert credit is not None
    assert credit["Montant"] == "1000.0"


def test_apply_profile_filter_ignores_rows():
    profile = profile_from_dict({**BASE, "filter": {"column": "État", "values": ["OK"]}})
    assert apply_profile(profile, {"Date opération": "05/01/2026", "Libellé": "A", "Débit": "1", "État": "ANNULÉ", "_line": "2"}) is None


def test_detect_profile_needs_every_header_and_prefers_the_most_specific():
    generic = profile_from_dict({**BASE, "id": "generique", "detect": {"headers": ["Libellé", "Débit"]}})
    specific = profile_from_dict(BASE)
    headers = ["Date opération", "Libellé", "Débit", "Crédit", "Solde"]
    assert detect_profile([generic, specific], headers) is specific
    assert detect_profile([specific], ["Date", "Commercant", "Montant"]) is None


def test_detect_profile_ties_are_not_guessed():
    one = profile_from_dict({**BASE, "id": "un"})
    two = profile_from_dict({**BASE, "id": "deux"})
    assert detect_profile([one, two], ["Date opération", "Libellé", "Débit", "Crédit"]) is None
