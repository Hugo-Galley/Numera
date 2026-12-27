"""Rôle suggéré à la création d'une catégorie : seul endroit où un nom est comparé."""
import pytest

from app.domain.category_roles import ROLES, SAVINGS_ROLES, suggested_role


@pytest.mark.parametrize(("name", "role"), [
    ("Investissement", "investissement"),
    ("Epargne", "epargne"),
    ("Épargne", "epargne"),
    ("Abonnement", "abonnement"),
    ("Salaire", "salaire"),
    ("SALAIRE", "salaire"),
    ("Interets", "interets"),
    ("Intérêts", "interets"),
    ("Intérêt", "interets"),
    ("Interet", "interets"),
    ("Dividendes", "interets"),
    ("Dividende", "interets"),
    ("Remboursement", "remboursement"),
    ("remboursement (reçu)", "remboursement"),
    ("Remboursements amis", "remboursement"),
    # Comme avant : seuls le salaire et le remboursement ignorent la casse, et rien n'est reconnu au milieu d'un nom
    ("investissement", None),
    ("abonnement", None),
    ("Abonnements", None),
    ("Mon salaire", None),
    ("Nourriture", None),
    ("", None),
])
def test_suggested_role(name, role):
    assert suggested_role(name) == role


def test_savings_roles_are_roles():
    assert SAVINGS_ROLES == ("investissement", "epargne")
    assert set(SAVINGS_ROLES) < set(ROLES)
