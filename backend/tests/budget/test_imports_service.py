"""Import CSV : caractérisation de bout en bout (écrite avant le découpage) et analyse pure."""
import json

from sqlalchemy.orm import sessionmaker

from app.models.categorization_rule import CategorizationRule
from app.models.category import Category
from app.models.import_log import ImportLog
from app.models.transaction import Transaction

CSV = "\n".join([
    "Date;Type;Commercant;Categorie;Montant;Note",
    "05/01/2026;Sortie;CB CARREFOUR;Alimentation;42,50;",
    "06/01/2026;;LOYER JANVIER;Logement;-700;loyer",
    ";;;;;",
    "07/01/2026;Sortie;Boulangerie;Divers;3,20;",
    "07/01/2026;Sortie;Boulangerie;Divers;3,20;",
    "32/01/2026;Sortie;Erreur;Divers;1;",
    "08/01/2026;Entree;Salaire;Revenus;2500;",
])


def _post(client, account_id, csv=CSV, mapping=None):
    data = {"account_id": str(account_id), "create_missing_categories": "true"}
    if mapping is not None:
        data["category_mapping"] = json.dumps(mapping)
    files = {"file": ("releve.csv", csv.encode("utf-8"), "text/csv")}
    return client.post("/import/commit", data=data, files=files)


def test_commit_import_end_to_end(client, db_session):
    account_id = client.post("/accounts", json={"name": "Courant", "type": "courant", "currency": "EUR"}).json()["id"]
    courses = Category(name="Courses", type="depense")
    db_session.add(courses)
    db_session.commit()
    db_session.add(CategorizationRule(patterns=["carrefour"], category_id=courses.id, merchant_name="Carrefour"))
    db_session.commit()

    body = _post(client, account_id, mapping={"Logement": "CREATE", "Divers": courses.id}).json()
    assert {k: body[k] for k in ("imported", "skipped", "errors", "created_categories")} == {
        "imported": 5, "skipped": 0, "errors": 1, "created_categories": 2}
    assert body["error_details"][0]["line"] == 7
    assert "Date invalide" in body["error_details"][0]["reason"]

    db_session.expire_all()
    rows = db_session.query(Transaction).order_by(Transaction.date, Transaction.id).all()
    assert [(t.merchant, t.type, t.amount) for t in rows] == [
        ("CB CARREFOUR", "Sortie", 42.5), ("LOYER JANVIER", "Sortie", 700.0),
        ("Boulangerie", "Sortie", 3.2), ("Boulangerie", "Sortie", 3.2), ("Salaire", "Entree", 2500.0)]
    assert rows[0].merchant_obj.name == "Carrefour"  # la règle rattache le marchand sans toucher au libellé
    assert rows[0].category_id == courses.id
    assert rows[2].category_id == courses.id
    assert {c.name for c in db_session.query(Category).all()} >= {"Logement", "Revenus"}
    assert [round(t.running_balance, 2) for t in rows] == [-42.5, -742.5, -745.7, -748.9, 1751.1]
    assert rows[1].note == "loyer"
    assert rows[0].note == "Imported CSV"

    again = _post(client, account_id, mapping={"Logement": "CREATE", "Divers": courses.id}).json()
    assert (again["imported"], again["skipped"], again["errors"]) == (0, 5, 1)
    assert db_session.query(Transaction).count() == 5
    assert db_session.query(ImportLog).count() == 2


def test_commit_import_rejects_unknown_account_and_bad_mapping(client):
    assert _post(client, 999).status_code == 404
    account_id = client.post("/accounts", json={"name": "C", "type": "courant", "currency": "EUR"}).json()["id"]
    files = {"file": ("x.csv", CSV.encode(), "text/csv")}
    response = client.post("/import/commit", data={"account_id": str(account_id), "category_mapping": "{oops"}, files=files)
    assert response.status_code == 422
    assert response.json() == {"detail": "JSON category_mapping invalide"}


def test_preview_reports_errors_and_repeats(client):
    files = {"file": ("releve.csv", CSV.encode("utf-8"), "text/csv")}
    body = client.post("/import/preview", data={"sample_size": "3"}, files=files).json()
    assert (body["total_rows"], body["invalid_rows"], body["delimiter"]) == (6, 1, ";")
    assert len(body["preview"]) == 3
    assert body["preview"][1]["Type"] == "Sortie"
    assert any("identique" in w for w in body["warnings"])


def _account(client):
    return client.post("/accounts", json={"name": "Courant", "type": "courant", "currency": "EUR"}).json()["id"]


def _csv(*rows):
    return "\n".join(["Date;Type;Commercant;Categorie;Montant;Note", *rows])


def _stored(db_session, account_id):
    db_session.expire_all()
    rows = (db_session.query(Transaction).filter(Transaction.account_id == account_id)
            .order_by(Transaction.date, Transaction.id).all())
    return [(t.merchant, t.type, round(t.running_balance, 2)) for t in rows]


def test_import_refuses_initial_balance_dated_after_existing_transactions(client, db_session):
    account_id = _account(client)
    _post(client, account_id, csv=_csv("10/01/2026;Sortie;Loyer;Logement;700;"))

    body = _post(client, account_id, csv=_csv("01/02/2026;Solde Initial;Solde;Divers;1000;")).json()

    assert (body["imported"], body["errors"]) == (0, 1)
    assert "première transaction" in body["error_details"][0]["reason"]
    assert _stored(db_session, account_id) == [("Loyer", "Sortie", -700.0)]


def test_import_refuses_initial_balance_dated_after_an_earlier_row_of_the_file(client, db_session):
    account_id = _account(client)

    body = _post(client, account_id, csv=_csv(
        "10/02/2026;Sortie;Courses;Divers;50;",
        "15/02/2026;Solde Initial;Solde;Divers;1000;",
    )).json()

    assert (body["imported"], body["errors"]) == (1, 1)
    assert _stored(db_session, account_id) == [("Courses", "Sortie", -50.0)]


def test_import_refuses_row_dated_before_the_initial_balance(client, db_session):
    account_id = _account(client)

    body = _post(client, account_id, csv=_csv(
        "01/02/2026;Solde Initial;Solde;Divers;1000;",
        "20/01/2026;Sortie;Courses;Divers;50;",
    )).json()

    assert (body["imported"], body["errors"]) == (1, 1)
    assert "Solde Initial" in body["error_details"][0]["reason"]
    assert _stored(db_session, account_id) == [("Solde", "Solde Initial", 1000.0)]


def test_import_refuses_row_dated_before_an_existing_initial_balance(client, db_session):
    account_id = _account(client)
    _post(client, account_id, csv=_csv("01/02/2026;Solde Initial;Solde;Divers;1000;"))

    body = _post(client, account_id, csv=_csv("20/01/2026;Sortie;Courses;Divers;50;")).json()

    assert (body["imported"], body["errors"]) == (0, 1)
    assert _stored(db_session, account_id) == [("Solde", "Solde Initial", 1000.0)]


def test_import_accepts_initial_balance_first_whatever_the_file_order(client, db_session):
    account_id = _account(client)

    body = _post(client, account_id, csv=_csv(
        "10/02/2026;Sortie;Courses;Divers;50;",
        "01/02/2026;Solde Initial;Solde;Divers;1000;",
    )).json()

    assert (body["imported"], body["errors"]) == (2, 0)
    assert _stored(db_session, account_id) == [("Solde", "Solde Initial", 1000.0), ("Courses", "Sortie", 950.0)]


def _fresh_count(db_session, account_id):
    session = sessionmaker(bind=db_session.get_bind())()
    try:
        return session.query(Transaction).filter(Transaction.account_id == account_id).count()
    finally:
        session.close()


def test_import_commits_nothing_when_balance_recalculation_fails(client, db_session, monkeypatch):
    account_id = _account(client)

    def broken(db, account_id):
        raise RuntimeError("recalcul interrompu")
    monkeypatch.setattr("app.services.budget.imports.recalculate_running_balances", broken)

    assert _post(client, account_id, csv=_csv("10/01/2026;Sortie;Loyer;Logement;700;")).status_code == 500

    assert _fresh_count(db_session, account_id) == 0  # aucune ligne enregistrée avec un solde faux
