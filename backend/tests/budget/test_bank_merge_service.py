"""Fusion d'une saisie et d'une opération bancaire, séparation, doublon possible (services/budget/bank_merge.py)."""
from datetime import datetime, timedelta

import pytest

from app.core.errors import BusinessRuleError
from app.domain.bank_matching import BankMatch
from app.models.category import Category
from app.models.transaction import Transaction
from app.services.budget import bank_merge
from tests.comptes.banking_fakes import make_account

DAY = datetime(2026, 11, 12)


def _tx(db, account_id, merchant, amount=42.5, days=0, external_ref=None, **extra):
    tx = Transaction(account_id=account_id, date=DAY + timedelta(days=days), month_label="2026-11", type="Sortie",
                     merchant=merchant, amount=amount, currency="EUR", original_amount=amount, running_balance=0.0,
                     external_ref=external_ref, **extra)
    db.add(tx)
    db.commit()
    return tx


@pytest.fixture
def setup(db_session):
    account = make_account(db_session)
    initial = Transaction(account_id=account.id, date=DAY - timedelta(days=30), month_label="2026-10",
                          type="Solde Initial", merchant="Solde Initial", amount=100.0, currency="EUR",
                          original_amount=100.0, running_balance=100.0)
    db_session.add(initial)
    food = Category(name="Alimentation", type="depense")
    db_session.add(food)
    db_session.commit()
    return account, food


def _rows(db, account_id):
    return db.query(Transaction).filter(Transaction.account_id == account_id, Transaction.type == "Sortie") \
        .order_by(Transaction.id).all()


def test_absorb_keeps_user_fields_and_takes_bank_reference(db_session, setup):
    account, food = setup
    manual = _tx(db_session, account.id, "Courses", days=-1, category_id=food.id, note="marché")
    bank = _tx(db_session, account.id, "CB CARREFOUR 1234", external_ref="r1", original_merchant="CB CARREFOUR 1234")

    bank_merge.merge_lines(db_session, survivor=manual, bank=bank)
    db_session.commit()

    [row] = _rows(db_session, account.id)
    assert (row.id, row.merchant, row.category_id, row.note, row.date) == (manual.id, "Courses", food.id, "marché",
                                                                            DAY - timedelta(days=1))
    assert (row.external_ref, row.original_merchant) == ("r1", "CB CARREFOUR 1234")
    assert row.bank_merge["merchant"] == "CB CARREFOUR 1234"
    assert row.running_balance == 57.5


def test_unmerge_restores_both_lines_and_never_proposes_the_manual_one_again(db_session, fresh_db, setup):
    account, food = setup
    manual = _tx(db_session, account.id, "Courses", days=-1, category_id=food.id)
    bank = _tx(db_session, account.id, "CB CARREFOUR 1234", external_ref="r1", original_merchant="CB CARREFOUR 1234")
    bank_merge.merge_lines(db_session, survivor=manual, bank=bank)
    db_session.commit()

    bank_merge.unmerge(db_session, manual.id)

    with fresh_db() as s:
        first, second = _rows(s, account.id)
        assert (first.merchant, first.external_ref, first.bank_merge, first.bank_match_ignored) == (
            "Courses", None, None, True)
        assert (second.merchant, second.external_ref, second.date, second.category_id) == (
            "CB CARREFOUR 1234", "r1", DAY, None)
        assert sorted(t.running_balance for t in (first, second)) == [15.0, 57.5]


def test_unmerge_of_a_line_that_was_not_merged_is_refused(db_session, setup):
    account, _ = setup
    manual = _tx(db_session, account.id, "Courses")
    with pytest.raises(BusinessRuleError):
        bank_merge.unmerge(db_session, manual.id)


def test_find_for_bank_line_skips_bank_lines_ignored_and_initial(db_session, setup):
    account, _ = setup
    _tx(db_session, account.id, "Autre banque", external_ref="r0")
    _tx(db_session, account.id, "Déjà refusée", bank_match_ignored=True)
    manual = _tx(db_session, account.id, "Courses", days=-1)
    bank = _tx(db_session, account.id, "CB CARREFOUR", external_ref="r1")

    found = bank_merge.find_manual_for(db_session, account.id, bank.date, bank.type, bank.amount, bank.merchant)

    assert found is not None
    assert found[0] == BankMatch(manual.id, True)
    assert found[1].id == manual.id


def test_find_for_manual_entry_only_proposes_unmerged_bank_lines(db_session, setup):
    account, _ = setup
    _tx(db_session, account.id, "Saisie", days=-1)
    merged = _tx(db_session, account.id, "Fusionnée", external_ref="r0", bank_merge={"merchant": "X"})
    bank = _tx(db_session, account.id, "CB CARREFOUR", external_ref="r1", days=-3)

    found = bank_merge.find_bank_for(db_session, account.id, DAY, "Sortie", 42.5, "Courses")

    assert found is not None
    assert found[1].id == bank.id
    assert found[0].sure is False
    assert merged.id != bank.id


def test_keep_both_clears_the_flag_and_ignores_the_manual_line(db_session, fresh_db, setup):
    account, _ = setup
    manual = _tx(db_session, account.id, "Café", amount=2.5)
    bank = _tx(db_session, account.id, "CB CAFE", amount=2.5, external_ref="r1", possible_duplicate_of_id=manual.id)

    bank_merge.keep_both(db_session, bank.id)

    with fresh_db() as s:
        assert s.get(Transaction, bank.id).possible_duplicate_of_id is None
        assert s.get(Transaction, manual.id).bank_match_ignored is True


def test_merge_duplicate_keeps_the_manual_line(db_session, fresh_db, setup):
    account, food = setup
    manual = _tx(db_session, account.id, "Café", amount=2.5, category_id=food.id)
    bank = _tx(db_session, account.id, "CB CAFE", amount=2.5, external_ref="r1", possible_duplicate_of_id=manual.id)

    kept = bank_merge.merge_duplicate(db_session, bank.id)

    assert kept.id == manual.id
    with fresh_db() as s:
        [row] = _rows(s, account.id)
        assert (row.id, row.category_id, row.external_ref, row.running_balance) == (manual.id, food.id, "r1", 97.5)


def test_merge_duplicate_without_flag_is_refused(db_session, setup):
    account, _ = setup
    bank = _tx(db_session, account.id, "CB CAFE", external_ref="r1")
    with pytest.raises(BusinessRuleError):
        bank_merge.merge_duplicate(db_session, bank.id)
