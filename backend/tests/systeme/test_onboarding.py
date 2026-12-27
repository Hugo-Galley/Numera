"""Onboarding du premier lancement : état persisté en base, jamais imposé à une instance qui a déjà des comptes."""
from app.db.system_settings import get_setting
from app.models.account import Account
from app.models.category import Category
from app.models.category_group import CategoryGroup


def _add_account(db_session):
    db_session.add(Account(name="Courant", type="courant", currency="EUR", active=True))
    db_session.commit()


def test_fresh_instance_is_pending_and_shown_on_start(client):
    body = client.get("/onboarding").json()

    assert body["status"] == "pending"
    assert body["show_on_start"] is True
    assert body["has_accounts"] is False
    assert body["focus"] == ["budget", "investments", "loans", "savings"]
    assert {p["id"] for p in body["category_presets"]} == {"essentiel", "detaille", "minimal"}


def test_instance_with_accounts_is_never_shown_even_if_never_completed(client, db_session):
    _add_account(db_session)

    body = client.get("/onboarding").json()

    assert body["status"] == "pending"
    assert body["show_on_start"] is False
    assert body["has_accounts"] is True


def test_completing_is_persisted_in_settings_with_focus(client, fresh_db):
    r = client.put("/onboarding", json={"status": "done", "focus": ["budget", "savings"]})

    assert r.status_code == 200
    assert r.json()["status"] == "done"
    assert r.json()["show_on_start"] is False
    with fresh_db() as s:
        assert get_setting(s, "onboarding.status") == "done"
        assert get_setting(s, "onboarding.focus") == "budget,savings"
    assert client.get("/onboarding").json()["focus"] == ["budget", "savings"]


def test_skipping_hides_it_and_replay_reopens_it(client):
    client.put("/onboarding", json={"status": "skipped"})
    assert client.get("/onboarding").json()["show_on_start"] is False

    client.put("/onboarding", json={"status": "pending"})
    assert client.get("/onboarding").json()["show_on_start"] is True


def test_unknown_status_or_focus_is_refused_and_nothing_written(client, db_session):
    assert client.put("/onboarding", json={"status": "maybe"}).status_code == 422
    assert client.put("/onboarding", json={"focus": ["crypto"]}).status_code == 422
    assert get_setting(db_session, "onboarding.status") is None


def test_empty_focus_is_refused(client):
    assert client.put("/onboarding", json={"focus": []}).status_code == 422


def test_preset_adds_missing_categories_without_touching_existing(client, db_session):
    db_session.add(Category(name="Nourriture", type="depense", category_group=CategoryGroup(name="Vie courante"), monthly_limit=300))
    db_session.commit()

    r = client.post("/onboarding/categories", json={"preset": "detaille"})

    assert r.status_code == 200
    assert r.json()["created"] > 0
    db_session.expire_all()
    nourriture = db_session.query(Category).filter_by(name="Nourriture").one()
    assert nourriture.monthly_limit == 300
    assert db_session.query(Category).count() == r.json()["created"] + 1
    # idempotent
    assert client.post("/onboarding/categories", json={"preset": "detaille"}).json()["created"] == 0


def test_unknown_preset_is_refused(client, db_session):
    assert client.post("/onboarding/categories", json={"preset": "inconnu"}).status_code == 422
    assert db_session.query(Category).count() == 0
