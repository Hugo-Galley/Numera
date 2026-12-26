"""Rôle d'une catégorie : suggéré à la création seulement, ensuite choisi par l'utilisateur."""
import json

import pytest

from app.models.category import Category
from app.services.systeme.onboarding import apply_category_preset
from app.services.systeme.seeds import seed_default_categories
from tests.api_data import account


def _create(client, **payload):
    response = client.post("/categories", json={"type": "depense", **payload})
    assert response.status_code == 201, response.text
    return response.json()


def _stored(fresh_db, category_id):
    with fresh_db() as s:
        return s.get(Category, category_id).role


def test_create_without_role_uses_the_suggestion(client, fresh_db):
    created = _create(client, name="Épargne")
    assert created["role"] == "epargne"
    assert _stored(fresh_db, created["id"]) == "epargne"
    assert _create(client, name="Nourriture")["role"] is None


def test_create_with_explicit_null_keeps_no_role(client, fresh_db):
    created = _create(client, name="Epargne", role=None)
    assert created["role"] is None
    assert _stored(fresh_db, created["id"]) is None


def test_create_with_chosen_role_wins_over_the_name(client, fresh_db):
    created = _create(client, name="Salaire", role="interets")
    assert _stored(fresh_db, created["id"]) == "interets"


def test_unknown_role_is_refused(client, db_session):
    assert client.post("/categories", json={"name": "X", "type": "depense", "role": "loisir"}).status_code == 422
    assert db_session.query(Category).count() == 0
    created = _create(client, name="Epargne")
    assert client.patch(f"/categories/{created['id']}", json={"role": "loisir"}).status_code == 422
    assert db_session.get(Category, created["id"]).role == "epargne"


def test_renaming_never_changes_the_role(client, fresh_db):
    savings, food = _create(client, name="Epargne"), _create(client, name="Nourriture")
    assert client.patch(f"/categories/{savings['id']}", json={"name": "Livrets"}).json()["role"] == "epargne"
    assert client.patch(f"/categories/{food['id']}", json={"name": "Investissement"}).json()["role"] is None
    assert _stored(fresh_db, savings["id"]) == "epargne"
    assert _stored(fresh_db, food["id"]) is None


def test_patch_sets_then_removes_the_role(client, fresh_db):
    food = _create(client, name="Livrets")
    assert client.patch(f"/categories/{food['id']}", json={"role": "epargne"}).status_code == 200
    assert _stored(fresh_db, food["id"]) == "epargne"
    assert client.patch(f"/categories/{food['id']}", json={"role": None}).status_code == 200
    assert _stored(fresh_db, food["id"]) is None


def test_csv_import_suggests_the_role(client, db_session):
    account_id = account(client)
    csv = "Date,Type,Commercant,Categorie,Montant\n2026-01-05,Sortie,Livret A,Epargne,50\n"
    response = client.post(
        "/import/commit", files={"file": ("releve.csv", csv, "text/csv")},
        data={"account_id": str(account_id), "create_missing_categories": "true", "category_mapping": json.dumps({})})
    assert response.status_code == 200, response.text
    assert db_session.query(Category).filter(Category.name == "Epargne").one().role == "epargne"


@pytest.mark.parametrize("fill", [seed_default_categories, lambda db: apply_category_preset(db, "detaille")])
def test_default_categories_have_their_role(db_session, fill):
    fill(db_session)
    roles = {c.name: c.role for c in db_session.query(Category).all() if c.role}
    assert roles == {"Abonnement": "abonnement", "Remboursement (recu)": "remboursement", "Salaire": "salaire",
                     "Dividendes": "interets"}
