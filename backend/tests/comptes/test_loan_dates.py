"""Dates d'un prêt et de ses remboursements anticipés : bornées comme les autres dates saisies (1900-2200)."""
from datetime import date

import pytest

from app.models.account import Account
from app.models.loan import Loan, LoanPrepayment

LOAN = {"name": "Auto", "principal": 10000, "annual_rate_pct": 3, "duration_months": 48, "start_date": "2026-01-05"}
OUT_OF_RANGE = ["0001-01-01", "1899-12-31", "2200-01-01", "9999-12-31"]


@pytest.mark.parametrize("day", OUT_OF_RANGE)
def test_loan_start_date_out_of_range_is_refused(client, fresh_db, day):
    assert client.post("/loans", json={**LOAN, "start_date": day}).status_code == 422
    with fresh_db() as s:
        assert s.query(Account).count() == 0
    assert client.get("/analytics/budget", params={"month": 11, "year": 2026}).status_code == 200


@pytest.mark.parametrize("day", OUT_OF_RANGE)
def test_loan_update_and_prepayment_dates_out_of_range_are_refused(client, fresh_db, day):
    loan_id = client.post("/loans", json=LOAN).json()["id"]
    assert client.patch(f"/loans/{loan_id}", json={"start_date": day}).status_code == 422
    assert client.post(f"/loans/{loan_id}/prepayments", json={"date": day, "amount": 100}).status_code == 422
    assert client.post(f"/loans/{loan_id}/simulate-prepayment", json={"date": day, "amount": 100}).status_code == 422
    with fresh_db() as s:
        assert s.get(Loan, loan_id).start_date == date(2026, 1, 5)
        assert s.query(LoanPrepayment).count() == 0


def test_loan_bounds_are_accepted(client):
    for day in ("1900-01-01", "2199-12-31"):
        assert client.post("/loans", json={**LOAN, "start_date": day}).status_code == 201


def test_old_prepayment_out_of_range_stays_readable(client, db_session):
    loan_id = client.post("/loans", json=LOAN).json()["id"]
    db_session.add(LoanPrepayment(loan_id=loan_id, date=date(2300, 1, 1), amount=100, mode="reduce_duration"))
    db_session.commit()
    resp = client.get(f"/loans/{loan_id}")
    assert resp.status_code == 200
    assert resp.json()["prepayments"][0]["date"] == "2300-01-01"
