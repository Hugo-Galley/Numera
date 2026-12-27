"""Groupes de catégories du Sankey : une vraie table, gérée depuis l'interface."""
import pytest

from app.models.category import Category
from app.models.category_group import CategoryGroup
from app.services.systeme.onboarding import apply_category_preset
from app.services.systeme.seeds import seed_all
from tests.api_data import ok


def _group(client, name, **extra):
    return ok(client.post("/category-groups", json={"name": name, **extra}))


def _category(client, name, group_id=None):
    return ok(client.post("/categories", json={"name": name, "type": "depense", "group_id": group_id}))


def _names(client):
    return [g["name"] for g in ok(client.get("/category-groups"))]


def test_create_list_and_link_a_group(client, fresh_db):
    group = _group(client, "  Loisirs ", color="#ec4899")
    assert group == {"id": group["id"], "name": "Loisirs", "color": "#ec4899", "position": 0}
    category = _category(client, "Sport", group["id"])
    assert (category["group_id"], category["group"]) == (group["id"], "Loisirs")
    with fresh_db() as s:
        assert s.get(Category, category["id"]).group_id == group["id"]


@pytest.mark.parametrize("name", ["loisirs", " LOISIRS "])
def test_name_already_taken_whatever_the_case_is_a_conflict(client, db_session, name):
    _group(client, "Loisirs")
    other = _group(client, "Énergie")
    assert client.post("/category-groups", json={"name": name}).status_code == 409
    assert client.patch(f"/category-groups/{other['id']}", json={"name": name}).status_code == 409
    assert client.post("/category-groups", json={"name": "éNERGIE"}).status_code == 409  # `lower()` de SQLite ignore les accents
    assert sorted(g.name for g in db_session.query(CategoryGroup)) == ["Loisirs", "Énergie"]
    # Changer seulement la casse de son propre nom reste permis
    assert ok(client.patch(f"/category-groups/{other['id']}", json={"name": "ÉNERGIE"}))["name"] == "ÉNERGIE"


@pytest.mark.parametrize("payload", [{"name": "  "}, {"name": "x" * 33}, {"name": None}, {"position": None}, {"position": 0}])
def test_invalid_values_are_refused(client, payload):
    group = _group(client, "Loisirs")
    assert client.patch(f"/category-groups/{group['id']}", json=payload).status_code == 422
    assert _names(client) == ["Loisirs"]


def test_renaming_a_group_renames_it_for_every_category(client):
    group = _group(client, "Vie Courante")
    for name in ("Courses", "Transport"):
        _category(client, name, group["id"])
    ok(client.patch(f"/category-groups/{group['id']}", json={"name": "Quotidien"}))
    assert {c["name"]: c["group"] for c in ok(client.get("/categories"))} == {"Courses": "Quotidien", "Transport": "Quotidien"}


def test_deleting_a_group_keeps_its_categories(client, fresh_db):
    group = _group(client, "Loisirs")
    category = _category(client, "Sport", group["id"])
    assert client.delete(f"/category-groups/{group['id']}").status_code == 204
    assert _names(client) == []
    with fresh_db() as s:
        assert s.get(Category, category["id"]).group_id is None
    assert [(c["name"], c["group"]) for c in ok(client.get("/categories"))] == [("Sport", None)]


def test_position_moves_the_group_and_renumbers_the_others(client):
    ids = {name: _group(client, name)["id"] for name in ("A", "B", "C")}
    ok(client.patch(f"/category-groups/{ids['C']}", json={"position": 1}))
    assert [(g["name"], g["position"]) for g in ok(client.get("/category-groups"))] == [("C", 1), ("A", 2), ("B", 3)]
    ok(client.patch(f"/category-groups/{ids['C']}", json={"position": 99}))  # au-delà du dernier : à la fin
    assert _names(client) == ["A", "B", "C"]
    assert _group(client, "0 nouveau")["position"] == 4  # un ordre est choisi : un nouveau groupe se place à la fin


def test_unknown_group_is_not_found(client, db_session):
    assert client.patch("/category-groups/9", json={"name": "X"}).status_code == 404
    assert client.delete("/category-groups/9").status_code == 404
    assert client.post("/categories", json={"name": "Sport", "type": "depense", "group_id": 9}).status_code == 404
    assert db_session.query(Category).count() == 0
    category = _category(client, "Sport")
    assert client.patch(f"/categories/{category['id']}", json={"group_id": 9}).status_code == 404


def test_patch_category_changes_then_removes_its_group(client):
    group = _group(client, "Loisirs")
    category = _category(client, "Sport")
    assert ok(client.patch(f"/categories/{category['id']}", json={"group_id": group["id"]}))["group"] == "Loisirs"
    assert ok(client.patch(f"/categories/{category['id']}", json={"name": "Vélo"}))["group"] == "Loisirs"
    assert ok(client.patch(f"/categories/{category['id']}", json={"group_id": None}))["group"] is None


def test_presets_reuse_an_existing_group_whatever_its_case(client, db_session):
    _group(client, "Vie Courante")
    apply_category_preset(db_session, "detaille")
    assert sorted(_names(client)) == ["Autres", "Fixe", "Loisirs", "Vie Courante"]
    assert db_session.query(Category).filter(Category.name == "Nourriture").one().group == "Vie Courante"


def test_startup_never_recreates_a_deleted_group(client, db_session):
    seed_all(db_session)
    fixe = next(g for g in ok(client.get("/category-groups")) if g["name"] == "Fixe")
    ok(client.delete(f"/category-groups/{fixe['id']}"))
    seed_all(db_session)
    assert "Fixe" not in _names(client)
    assert db_session.query(Category).filter(Category.name == "Abonnement").one().group is None


@pytest.mark.parametrize("path", ["/categories", "/category-groups", "/analytics/sankey?month=11&year=2026"])
def test_query_count_does_not_follow_the_number_of_categories(client, db_session, measure_queries, frozen_clock, path):
    from tests.api_data import account, transaction

    main = account(client)

    def add(count, prefix):
        for i in range(count):
            group = _group(client, f"{prefix} groupe {i}")
            category = _category(client, f"{prefix} {i}", group["id"])
            transaction(client, main, "2026-11-05", "Sortie", 10 + i, category_id=category["id"])

    def queries():
        db_session.expire_all()
        response, count = measure_queries(lambda: client.get(path))
        assert response.status_code == 200
        return count

    add(2, "a")
    few = queries()
    add(12, "b")
    assert queries() == few
