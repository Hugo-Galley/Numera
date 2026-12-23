"""Export fiscal : même périmètre et mêmes conversions que les revenus du budget ; cellules protégées des formules."""
import csv
import io

import pytest

from app.domain.tax_export import DAYS, EUR, ExportRow, render_csv

pytestmark = pytest.mark.usefixtures("frozen_clock")  # 16 novembre 2026


def _account(client, name="Courant", type_="courant", currency="EUR", **extra):
    resp = client.post("/accounts", json={"name": name, "type": type_, "currency": currency, **extra})
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


def _income(client, account_id, date, amount, *, type_="Entree", **extra):
    resp = client.post("/transactions", json={
        "account_id": account_id, "date": f"{date}T00:00:00", "type": type_, "amount": amount, "merchant": "Employeur", **extra})
    assert resp.status_code == 201, resp.text


def _rows(client):
    resp = client.get("/tax/export", params={"year": 2026})
    assert resp.status_code == 200, resp.text
    return list(csv.reader(io.StringIO(resp.content.decode("utf-8-sig")), delimiter=";"))


def _amount(rows, section, label):
    return next(float(r[2].replace(",", ".")) for r in rows if r[0] == section and label in r[1])


def _total_income(client):
    return _amount(_rows(client), "Revenus", "Total")


def test_foreign_currency_income_is_converted(client):
    """1080 $ au taux de repli de 1,08 : 1000 €, comme dans le budget."""
    _income(client, _account(client, currency="USD"), "2026-03-01", 1080, currency="USD")

    budget = client.get("/analytics/budget", params={"month": 3, "year": 2026}).json()

    assert _total_income(client) == 1000 == budget["revenus_totaux"]


def test_a_category_fed_in_two_currencies_is_a_single_line(client):
    category = client.post("/categories", json={"name": "Salaire", "type": "revenu"}).json()["id"]
    _income(client, _account(client), "2026-03-01", 500, category_id=category)
    _income(client, _account(client, "US", currency="USD"), "2026-03-01", 1080, currency="USD", category_id=category)

    lines = [r for r in _rows(client) if r[0] == "Revenus" and r[1] == "Salaire"]

    assert [line[2] for line in lines] == ["1500,00"]


def test_third_party_account_income_is_not_mine(client):
    _income(client, _account(client), "2026-03-01", 100)
    _income(client, _account(client, "Papa", held_for="Papa"), "2026-03-01", 9000)

    assert _total_income(client) == 100


def test_upcoming_income_is_not_received_yet(client):
    account_id = _account(client)
    _income(client, account_id, "2026-11-16", 100)
    _income(client, account_id, "2026-11-17", 5000)

    assert _total_income(client) == 100


def test_life_insurance_interest_is_not_taxable_income(client):
    """Intérêts du fonds euros : imposés au rachat seulement. Ceux d'un livret restent des revenus."""
    _income(client, _account(client, "AV", "assurance_vie"), "2026-03-01", 300, type_="Interets")
    _income(client, _account(client, "Livret", "epargne"), "2026-03-01", 12.5, type_="Interets")

    assert _total_income(client) == 12.5


def test_upcoming_per_deposit_is_not_deductible_yet(client):
    per = _account(client, "PER", "investissement", tax_wrapper="per")
    for date, amount in (("2026-02-01", 1000), ("2026-12-01", 500)):
        client.post("/investment-transactions", json={"account_id": per, "date": f"{date}T00:00:00", "type": "versement", "amount": amount})

    assert _amount(_rows(client), "Frais et déductions", "PER") == 1000


def test_upcoming_telework_days_are_not_counted(client, db_session):
    from datetime import date

    from app.models.salary_config import SalaryConfig
    from app.models.telecommuting_day import TelecommutingDay

    config = SalaryConfig(salary_account_id=_account(client), net_salary=2500.0, ticket_value=9.0, ticket_employee_share=4.5)
    db_session.add(config)
    db_session.flush()
    for day in (date(2026, 11, 16), date(2026, 11, 17)):
        db_session.add(TelecommutingDay(salary_config_id=config.id, date=day, month_label="2026-11"))
    db_session.commit()

    assert _amount(_rows(client), "Frais et déductions", "télétravail") == 1


def test_category_name_cannot_be_a_formula(client):
    category = client.post("/categories", json={"name": '=HYPERLINK("http://x")', "type": "revenu"}).json()["id"]
    _income(client, _account(client), "2026-01-02", 5, category_id=category)

    labels = [r[1] for r in _rows(client)]

    assert "'=HYPERLINK(\"http://x\")" in labels
    assert not any(cell.startswith("=") for row in _rows(client) for cell in row)


def test_every_text_cell_is_protected():
    text = render_csv([ExportRow("@s", "+l", 1.0, DAYS, "-b"), ExportRow("s", "l", 2.0, EUR)], ["=h"], {EUR: "EUR", DAYS: "=d"})

    assert text.lstrip("﻿").splitlines() == ["'=h", "'@s;'+l;1;'=d;'-b", "s;l;2,00;EUR;"]


# ── Page Fiscalité : opérations à venir ───────────────────────────────────────────────────────────

def test_upcoming_deposits_do_not_use_the_wrapper_ceilings(client):
    for wrapper in ("pea", "per", "pee"):
        account_id = _account(client, wrapper, "investissement", tax_wrapper=wrapper)
        for date, amount in (("2026-11-16", 200), ("2026-11-20", 500)):
            client.post("/investment-transactions", json={
                "account_id": account_id, "date": f"{date}T00:00:00", "type": "versement", "amount": amount})

    cards = {c["kind"]: c for c in client.get("/tax/overview").json()["wrappers"]}

    assert {kind: card["current"] for kind, card in cards.items()} == {"pea": 200, "per": 200, "pee": 200}
