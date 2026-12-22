"""Rapprochement saisie manuelle / opération bancaire : règle de confiance, calcul pur."""
from datetime import datetime, timedelta

from app.domain.bank_matching import BankMatch, MatchLine, labels_match, match

DAY = datetime(2026, 11, 12)


def _line(id_, merchant="Courses", days=0, amount=42.5, type_="Sortie", merchant_id=None):
    return MatchLine(id=id_, date=DAY + timedelta(days=days), type=type_, amount=amount, merchant=merchant,
                     merchant_id=merchant_id)


BANK = _line(0, merchant="CB CARREFOUR 1234 PARIS")


def test_single_candidate_within_two_days_is_sure():
    assert match(BANK, [_line(1, days=-2)]) == BankMatch(candidate_id=1, sure=True)


def test_single_candidate_far_without_label_is_doubt():
    assert match(BANK, [_line(1, days=-4)]) == BankMatch(candidate_id=1, sure=False)


def test_single_candidate_far_with_matching_label_is_sure():
    assert match(BANK, [_line(1, merchant="Carrefour", days=-4)]) == BankMatch(candidate_id=1, sure=True)


def test_same_canonical_merchant_is_sure():
    bank = _line(0, merchant="PRLV SEPA FREE MOBILE", merchant_id=7)
    assert match(bank, [_line(1, merchant="Forfait", days=-5, merchant_id=7)]) == BankMatch(1, True)


def test_two_identical_candidates_is_doubt_on_the_closest():
    assert match(BANK, [_line(1, days=-3), _line(2, days=-1)]) == BankMatch(candidate_id=2, sure=False)


def test_two_identical_candidates_same_day_keeps_lowest_id():
    assert match(BANK, [_line(5), _line(3)]) == BankMatch(candidate_id=3, sure=False)


def test_amount_type_and_window_must_match():
    candidates = [
        _line(1, amount=42.49),
        _line(2, type_="Entree"),
        _line(3, days=-6),
        _line(4, days=6),
    ]
    assert match(BANK, candidates) is None


def test_amount_compared_to_the_cent():
    assert match(_line(0, amount=0.1 + 0.2), [_line(1, amount=0.3)]) == BankMatch(1, True)


def test_no_candidate_is_none():
    assert match(BANK, []) is None


def test_labels_match_ignores_case_accents_digits():
    assert labels_match("Café Léon", "CB CAFE LEON 12/11")
    assert not labels_match("Courses", "CB CARREFOUR")
    assert not labels_match("", "CB CARREFOUR")
    assert not labels_match("123", "CB 123")


def test_foreign_match_is_always_a_doubt_on_the_closest_amount():
    from datetime import datetime

    from app.domain.bank_matching import BankMatch, MatchLine, match_foreign

    def line(line_id, amount, day=15, tx_type="Sortie"):
        return MatchLine(id=line_id, date=datetime(2026, 11, day), type=tx_type, amount=amount, merchant="AMAZON US")

    debit = line(0, 100.0)
    assert match_foreign(debit, [line(1, 104.0), line(2, 99.5, day=12)]) == BankMatch(2, sure=False)
    assert match_foreign(debit, [line(1, 105.1), line(2, 100.0, day=9), line(3, 100.0, tx_type="Entree")]) is None
