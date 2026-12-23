"""Reste dû par devise (`domain/reimbursements.py`), sans base."""
from app.domain.reimbursements import summarize_dues


def test_currencies_are_never_added_together_and_the_most_frequent_comes_first():
    summary = summarize_dues([("Paul", "USD", 500.0), ("Zoé", "EUR", 10.0), ("Luc", "EUR", 20.0)])
    assert summary["total_due"] == [{"currency": "EUR", "amount": 30.0}, {"currency": "USD", "amount": 500.0}]
    assert [d["debtor"] for d in summary["debtors"]] == ["Luc", "Zoé", "Paul"]


def test_same_debtor_with_another_case_is_one_row_rounded_to_the_cent():
    summary = summarize_dues([(" Paul", "EUR", 0.1), ("PAUL", "EUR", 0.2)])
    assert summary["debtors"] == [{"debtor": "Paul", "claims": 2, "due": [{"currency": "EUR", "amount": 0.3}]}]
