"""Export fiscal CSV : revenus, déductions, dividendes et plus-values d'une année."""
import csv
import io
from datetime import date

import pytest

from app.models.salary_config import SalaryConfig
from app.models.telecommuting_day import TelecommutingDay
from tests.investissement.test_tax_api import YEAR, _account, _at, _cto_with_sale_and_dividend, _versement, offline_market  # noqa: F401

pytestmark = pytest.mark.usefixtures("frozen_clock", "offline_market")


def _rows(response) -> list[list[str]]:
    assert response.status_code == 200, response.text
    text = response.content.decode("utf-8-sig")
    return list(csv.reader(io.StringIO(text), delimiter=";"))


def _find(rows, section, label_part):
    return next(r for r in rows if r[0] == section and label_part in r[1])


def _income(client, account_id, when, amount, category_id=None):
    resp = client.post("/transactions", json={
        "account_id": account_id, "date": when, "type": "Entree", "merchant": "Employeur",
        "amount": amount, "category_id": category_id,
    })
    assert resp.status_code == 201, resp.text


def test_export_is_a_csv_attachment_with_bom_and_header(client, db_session):
    response = client.get(f"/tax/export?year={YEAR}")
    assert response.headers["content-type"].startswith("text/csv")
    assert f"fiscal-{YEAR}.csv" in response.headers["content-disposition"]
    assert response.content.startswith(b"\xef\xbb\xbf")
    assert _rows(response)[0] == ["Section", "Libellé", "Montant", "Unité", "Case"]


def test_export_lists_income_by_category_for_the_year_only(client, db_session):
    courant = _account(client, name="Courant", type_="courant")["id"]
    cat = client.post("/categories", json={"name": "Salaire", "type": "revenu"}).json()["id"]
    _income(client, courant, _at(3, 5), 2000.0, cat)
    _income(client, courant, _at(4, 5), 2100.0, cat)
    _income(client, courant, _at(4, 6, YEAR - 1), 999.0, cat)

    rows = _rows(client.get(f"/tax/export?year={YEAR}"))
    assert _find(rows, "Revenus", "Salaire")[2] == "4100,00"
    assert _find(rows, "Revenus", "Total")[2] == "4100,00"
    assert _find(rows, "Revenus", "Total")[3] == "EUR"


def test_export_deductions_per_contributions_and_telework_days(client, db_session):
    per = _account(client, name="PER", tax_wrapper="per")["id"]
    _versement(client, per, 1500.0, date_iso=_at(5, 2))
    _versement(client, per, 800.0, date_iso=_at(5, 2, YEAR - 1))
    courant = _account(client, name="Courant", type_="courant")["id"]
    config = SalaryConfig(salary_account_id=courant, net_salary=2500.0, ticket_value=9.0, ticket_employee_share=4.5)
    db_session.add(config)
    db_session.flush()
    for day in (date(YEAR, 2, 3), date(YEAR, 2, 4), date(YEAR - 1, 2, 3)):
        db_session.add(TelecommutingDay(salary_config_id=config.id, date=day, month_label=day.strftime("%Y-%m")))
    db_session.commit()

    rows = _rows(client.get(f"/tax/export?year={YEAR}"))
    per_row = _find(rows, "Frais et déductions", "PER")
    assert (per_row[2], per_row[3], per_row[4]) == ("1500,00", "EUR", "6NS")
    telework = _find(rows, "Frais et déductions", "télétravail")
    assert (telework[2], telework[3]) == ("2", "jours")


def test_export_dividends_and_gains_match_the_annual_report(client, db_session):
    _cto_with_sale_and_dividend(client, db_session)
    rows = _rows(client.get(f"/tax/export?year={YEAR}"))
    assert _find(rows, "Dividendes", "Total")[2:5] == ["50,00", "EUR", "2DC"]
    assert _find(rows, "Plus-values", "Total plus-values")[2:5] == ["120,00", "EUR", "3VG"]
    assert _find(rows, "Plus-values", "Total moins-values")[2:5] == ["0,00", "EUR", "3VH"]
    assert _find(rows, "Dividendes", "CTO")[2] == "50,00"


def test_export_amounts_are_never_negative_losses_go_to_moins_values(client, db_session):
    from app.repositories.investissement import security_prices
    account = _account(client, name="CTO", tax_wrapper="cto")
    client.post("/holdings/baseline", json={
        "account_id": account["id"], "date": _at(1, 5),
        "holdings": [{"ticker": "CW8.PA", "asset_name": "MSCI World", "quantity": 10, "buy_price_avg": 100.0, "currency": "EUR"}],
    })
    security_prices.store_price(db_session, "CW8.PA", date(YEAR, 6, 15), 80.0, "EUR")
    db_session.commit()
    client.post("/investment-transactions", json={
        "account_id": account["id"], "date": _at(6, 15), "type": "vente", "amount": 320.0,
        "ticker": "CW8.PA", "quantity": 4, "unit_price": 80.0,
    })
    rows = _rows(client.get(f"/tax/export?year={YEAR}"))
    assert _find(rows, "Plus-values", "CTO")[1].startswith("Moins-value")
    assert _find(rows, "Plus-values", "CTO")[2] == "80,00"
    assert _find(rows, "Plus-values", "Total moins-values")[2] == "80,00"
    for row in rows[1:]:
        if row[3] in ("EUR", "jours") and row[2]:
            assert not row[2].startswith("-"), row


def test_export_defaults_to_current_year_and_rejects_absurd_year(client, db_session):
    assert client.get("/tax/export").status_code == 200
    assert client.get("/tax/export?year=1800").status_code == 422
