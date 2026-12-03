"""Calculs purs de `app/domain/finance.py` : type de transaction normalisé (règle 9) et effet sur le solde."""
import pytest

from app.domain.finance import apply_transaction_to_balance, normalize_transaction_type


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Entree", "Entree"),
        ("entrée", "Entree"),
        ("Entré", "Entree"),
        ("entre", "Entree"),
        ("in", "Entree"),
        ("CREDIT", "Entree"),
        ("Sortie", "Sortie"),
        ("out", "Sortie"),
        ("debit", "Sortie"),
        ("Débit", "Sortie"),
        ("Solde Initial", "Solde Initial"),
        ("solde_initial", "Solde Initial"),
        ("Interets", "Interets"),
        ("intérêts", "Interets"),
        ("interet", "Interets"),
        ("Intérêt", "Interets"),
        ("interests", "Interets"),
    ],
)
def test_normalize_transaction_type_maps_known_spellings(raw: str, expected: str):
    assert normalize_transaction_type(raw) == expected


def test_numbers_export_type_header_value_becomes_initial_balance():
    """Règle 9 : l'export Numbers met « type » sur la ligne du solde de départ ; c'est voulu."""
    assert normalize_transaction_type("type") == "Solde Initial"
    assert normalize_transaction_type("  Type  ") == "Solde Initial"


def test_normalize_transaction_type_ignores_surrounding_spaces():
    assert normalize_transaction_type("  sortie\t") == "Sortie"


@pytest.mark.parametrize("raw", ["", "virement", "achat", "entrees"])
def test_normalize_transaction_type_rejects_unknown_values(raw: str):
    with pytest.raises(ValueError, match="Unsupported transaction type"):
        normalize_transaction_type(raw)


@pytest.mark.parametrize(
    ("kind", "expected"),
    [("Entree", 130.0), ("Interets", 130.0), ("Sortie", 70.0), ("Solde Initial", 30.0)],
)
def test_apply_transaction_to_balance(kind: str, expected: float):
    """Entrée et intérêts ajoutent, sortie retranche, le solde initial remplace le solde courant."""
    assert apply_transaction_to_balance(100.0, kind, 30.0) == expected


def test_apply_transaction_to_balance_rejects_unknown_type():
    with pytest.raises(ValueError, match="Unsupported transaction type"):
        apply_transaction_to_balance(100.0, "Virement", 30.0)
