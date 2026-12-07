"""Profils de banques livrés : un fichier synthétique par profil, détection, aperçu sans écriture, import idempotent."""
from pathlib import Path

import pytest

from app.domain.csv_import import parse_row
from app.domain.import_profiles import parse_file
from app.models.transaction import Transaction
from app.services.budget.import_profiles import PROFILES_DIR, list_profiles

SAMPLES = PROFILES_DIR / "samples"
# profil -> (lignes lues, lignes ignorées par le profil, première ligne : date, marchand, type, montant)
EXPECTED = {
    "revolut": (3, 2, ("2026-01-05", "Café du Coin", "Sortie", 3.4)),
    "boursorama": (3, 0, ("2026-01-05", 'CARTE 05/01/26 SUPERMARCHE FICTIF', "Sortie", 42.5)),
    "n26": (3, 0, ("2026-01-05", "Boulangerie Fictive", "Sortie", 2.8)),
}


def _sample(name):
    return (SAMPLES / f"{name}.csv").read_bytes()


def test_every_shipped_profile_has_a_sample_and_a_test():
    ids = {p.id for p in list_profiles()}
    assert ids == set(EXPECTED)
    assert {p.stem for p in SAMPLES.glob("*.csv")} == ids


@pytest.mark.parametrize("profile_id", sorted(EXPECTED))
def test_profile_is_detected_and_every_row_is_valid(profile_id):
    count, ignored, (date, merchant, tx_type, amount) = EXPECTED[profile_id]
    parsed = parse_file(_sample(profile_id), list_profiles())
    assert parsed.profile is not None
    assert parsed.profile.id == profile_id
    assert (len(parsed.rows), parsed.ignored) == (count, ignored)
    first = parse_row(parsed.rows[0])
    assert (first.date.strftime("%Y-%m-%d"), first.merchant, first.type, first.amount) == (date, merchant, tx_type, amount)
    for row in parsed.rows:
        parse_row(row)  # aucune ligne invalide


def test_numbers_format_is_never_taken_for_a_profile():
    parsed = parse_file(b"Date;Type;Commercant;Montant\n05/01/2026;Sortie;X;3,20\n", list_profiles())
    assert parsed.profile is None
    assert len(parsed.rows) == 1


def test_explicit_none_disables_detection_and_unknown_id_is_refused():
    from app.core.errors import BusinessRuleError
    with pytest.raises(BusinessRuleError):  # le fichier Revolut n'a pas les colonnes Date/Commercant/Montant
        parse_file(_sample("revolut"), list_profiles(), selection="none")
    with pytest.raises(BusinessRuleError):
        parse_file(_sample("revolut"), list_profiles(), selection="inconnu")


def test_boursorama_extras_land_in_category_and_note():
    parsed = parse_file(_sample("boursorama"), list_profiles())
    assert parsed.rows[1]["Categorie"] == "Salaires"
    assert parsed.rows[1]["Note"] == "paie de janvier"
    assert parse_row(parsed.rows[1]).amount == 2000.0


def test_n26_merchant_falls_back_to_payment_reference():
    parsed = parse_file(_sample("n26"), list_profiles())
    assert parse_row(parsed.rows[2]).merchant == "Retrait distributeur"


# --- API -------------------------------------------------------------------------------------------------

@pytest.fixture
def account_id(client):
    return client.post("/accounts", json={"name": "Courant", "type": "courant", "currency": "EUR"}).json()["id"]


def _upload(name):
    return {"file": (f"{name}.csv", _sample(name), "text/csv")}


def test_profiles_route_lists_profiles_with_their_status(client):
    body = client.get("/import/profiles").json()
    by_id = {p["id"]: p for p in body}
    assert set(by_id) == set(EXPECTED)
    assert by_id["revolut"]["verified"] is True
    assert by_id["revolut"]["name"] == "Revolut"
    assert by_id["n26"]["verified"] is False


def test_preview_detects_the_profile_and_writes_nothing(client, db_session, account_id):
    body = client.post("/import/preview", files=_upload("revolut"), data={"account_id": str(account_id)}).json()
    assert body["profile"] == {"id": "revolut", "name": "Revolut", "verified": True, "detected": True}
    assert (body["total_rows"], body["ignored_rows"], body["invalid_rows"]) == (3, 2, 0)
    assert (body["duplicate_rows"], body["new_rows"]) == (0, 3)
    assert (body["first_date"], body["last_date"]) == ("2026-01-05", "2026-01-09")
    assert (body["total_in"], body["total_out"]) == (500.0, 703.4)
    assert body["preview"][0]["Commercant"] == "Café du Coin"
    assert body["preview"][0]["duplicate"] is False
    assert db_session.query(Transaction).count() == 0


def test_preview_reports_duplicates_and_categories_to_create(client, account_id):
    files = _upload("boursorama")
    assert client.post("/import/commit", data={"account_id": str(account_id), "create_missing_categories": "true"},
                       files=files).json()["imported"] == 3
    body = client.post("/import/preview", files=_upload("boursorama"), data={"account_id": str(account_id)}).json()
    assert (body["duplicate_rows"], body["new_rows"]) == (3, 0)
    assert body["preview"][0]["duplicate"] is True
    assert body["unknown_categories"] == []  # déjà créées par le premier import


def test_preview_lists_categories_that_would_be_created(client):
    body = client.post("/import/preview", files=_upload("boursorama")).json()
    assert body["unknown_categories"] == ["Alimentation", "Logement", "Salaires"]
    assert body["duplicate_rows"] == 0  # sans compte, pas de comparaison à la base


def test_preview_with_explicit_profile_and_unknown_profile(client):
    ok = client.post("/import/preview", files=_upload("n26"), data={"profile": "n26"}).json()
    assert ok["profile"]["detected"] is False
    assert ok["profile"]["id"] == "n26"
    assert client.post("/import/preview", files=_upload("n26"), data={"profile": "xxx"}).status_code == 422


def test_preview_warns_when_file_currency_differs_from_account(client):
    usd = client.post("/accounts", json={"name": "USD", "type": "courant", "currency": "USD"}).json()["id"]
    body = client.post("/import/preview", files=_upload("revolut"), data={"account_id": str(usd)}).json()
    assert any("EUR" in w and "USD" in w for w in body["warnings"])


def test_commit_with_detected_profile_is_idempotent_and_recomputes_balances(client, db_session, account_id):
    data = {"account_id": str(account_id), "create_missing_categories": "true"}
    first = client.post("/import/commit", data=data, files=_upload("revolut")).json()
    assert (first["imported"], first["skipped"], first["errors"]) == (3, 0, 0)
    rows = db_session.query(Transaction).order_by(Transaction.date).all()
    assert [(t.merchant, t.type, t.amount) for t in rows] == [
        ("Café du Coin", "Sortie", 3.4), ("Virement de Alex Test", "Entree", 500.0), ("Loyer Test", "Sortie", 700.0)]
    assert [round(t.running_balance, 2) for t in rows] == [-3.4, 496.6, -203.4]
    second = client.post("/import/commit", data=data, files=_upload("revolut")).json()
    assert (second["imported"], second["skipped"]) == (0, 3)
    assert db_session.query(Transaction).count() == 3


def test_profiles_dir_is_a_directory_of_toml_files():
    assert isinstance(PROFILES_DIR, Path)
    assert sorted(p.stem for p in PROFILES_DIR.glob("*.toml")) == sorted(EXPECTED)


# --- Chargement et profil « communautaire » (débit/crédit, lignes d'en-tête à sauter) ----------------------

CONTRIBUTED = '''
id = "banque-test"
name = "Banque Test"
delimiter = ";"
skip_lines = 2
[detect]
headers = ["Date opération", "Libellé", "Débit euros", "Crédit euros"]
[columns]
date = "Date opération"
merchant = "Libellé"
debit = "Débit euros"
credit = "Crédit euros"
'''


def test_contributed_profile_with_debit_credit_and_preamble(tmp_path):
    from app.services.budget.import_profiles import load_profiles
    (tmp_path / "banque-test.toml").write_text(CONTRIBUTED, encoding="utf-8")
    profiles = load_profiles(tmp_path)
    csv = ("Compte courant n° 0000\nPériode du 01/01 au 31/01\n"
           "Date opération;Libellé;Débit euros;Crédit euros\n"
           "05/01/2026;PRLV EAU;12,30;\n06/01/2026;VIR SALAIRE;;1 500,00\n").encode()
    parsed = parse_file(csv, profiles)
    assert parsed.profile is not None
    assert parsed.profile.id == "banque-test"
    got = [parse_row(r) for r in parsed.rows]
    assert [(r.type, r.amount) for r in got] == [("Sortie", 12.3), ("Entree", 1500.0)]


def test_load_profiles_names_the_broken_file_and_refuses_duplicates(tmp_path):
    from app.services.budget.import_profiles import load_profiles
    (tmp_path / "casse.toml").write_text('id = "casse"\n', encoding="utf-8")
    with pytest.raises(ValueError, match=r"casse\.toml"):
        load_profiles(tmp_path)
    (tmp_path / "casse.toml").unlink()
    (tmp_path / "a.toml").write_text(CONTRIBUTED, encoding="utf-8")
    (tmp_path / "b.toml").write_text(CONTRIBUTED, encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate"):
        load_profiles(tmp_path)
