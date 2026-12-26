"""Repérage pur des dépenses récurrentes : rythme, montant, libellé, arrêt, refus, récurrence déjà connue."""
from datetime import date, timedelta
from itertools import count

import pytest

from app.domain.subscription_detection import (
    KnownRule,
    Payment,
    Refusal,
    Series,
    display_name,
    find_series,
    is_covered,
    is_mirrored,
    is_refused,
    schedule,
)

TODAY = date(2026, 11, 16)
_ids = count(1)


def _pay(day: date, amount: float = 13.49, label: str = "NETFLIX.COM", **values) -> Payment:
    return Payment(next(_ids), values.pop("account_id", 1), day, label, amount, values.pop("currency", "EUR"),
                   values.pop("debit", amount), **values)


def _monthly(amounts: list[float], label: str = "NETFLIX.COM", day: int = 5) -> list[Payment]:
    """Un prélèvement par mois, le dernier en novembre 2026."""
    months = [divmod(2026 * 12 + 10 - back, 12) for back in range(len(amounts))][::-1]
    return [_pay(date(year, month + 1, day), amount, label) for (year, month), amount in zip(months, amounts, strict=True)]


def _found(payments: list[Payment]) -> list[tuple[str, int, float]]:
    return [(s.frequency, len(s.payments), s.last.amount) for s in find_series(payments, TODAY)]


# --- Rythme ---

def test_two_identical_purchases_the_same_week_are_not_a_subscription():
    assert _found([_pay(date(2026, 11, 10)), _pay(date(2026, 11, 13))]) == []


def test_two_identical_monthly_payments_are_enough():
    assert _found(_monthly([13.49, 13.49])) == [("monthly", 2, 13.49)]


def test_two_monthly_payments_of_different_amounts_are_not_enough():
    assert _found(_monthly([22.0, 25.0])) == []


def test_quarterly_and_yearly_rhythms():
    quarterly = [_pay(date(2026, m, 12), 45.0, "EAU DE PARIS") for m in (4, 7, 10)]
    yearly = [_pay(date(2025, 3, 2), 120.0, "ASSURANCE HABITATION"), _pay(date(2026, 3, 4), 126.0, "ASSURANCE HABITATION")]
    assert _found(quarterly) == [("quarterly", 3, 45.0)]
    assert _found(yearly) == [("yearly", 2, 126.0)]


def test_a_single_yearly_payment_is_never_proposed():
    assert _found([_pay(date(2026, 3, 4), 126.0)]) == []


def test_weekend_shift_and_one_skipped_month_keep_the_rhythm():
    days = [date(2026, 6, 5), date(2026, 7, 6), date(2026, 9, 7), date(2026, 10, 5), date(2026, 11, 3)]
    assert _found([_pay(d) for d in days]) == [("monthly", 5, 13.49)]


def test_irregular_shopping_is_not_a_subscription():
    days = [date(2026, 11, 14), date(2026, 11, 2), date(2026, 10, 21), date(2026, 10, 3), date(2026, 9, 28), date(2026, 9, 1)]
    assert _found([_pay(d, 50.0, "SUPERMARCHE") for d in days]) == []


# --- Montant ---

def test_price_change_is_one_series_with_the_last_price():
    assert _found(_monthly([13.49, 13.49, 15.99, 15.99])) == [("monthly", 4, 15.99)]


def test_very_different_amounts_are_not_one_series():
    assert _found(_monthly([20.0, 95.0, 41.0, 130.0], "SALON")) == []


def test_free_trial_is_left_out():
    assert _found(_monthly([0.99, 13.49, 13.49, 13.49])) == [("monthly", 3, 13.49)]


def test_two_subscriptions_and_a_purchase_under_the_same_label():
    payments = _monthly([2.99] * 3, "APPLE.COM/BILL", 5) + _monthly([10.99] * 4, "APPLE.COM/BILL", 12)
    payments.append(_pay(date(2026, 10, 25), 49.0, "APPLE.COM/BILL"))
    found = find_series(payments, TODAY)
    assert sorted((s.last.amount, len(s.payments)) for s in found) == [(2.99, 3), (10.99, 4)]
    assert len({s.key for s in found}) == 2


# --- Libellé, compte, devise ---

def test_references_dates_and_truncation_do_not_split_a_series():
    labels = ["PRLV SEPA NETFLIX INTERNATIONAL 8842", "PRLV SEPA NETFLIX INTERNATIONAL BV 9120 OCTOBRE", "PRLV SEPA NETFLIX INTERNATIONAL BV"]
    assert _found([_pay(p.day, label=label) for p, label in zip(_monthly([1.0] * 3), labels, strict=True)]) == [("monthly", 3, 13.49)]


def test_label_without_any_word_still_makes_a_series():
    assert _found(_monthly([4.0] * 3, "1337")) == [("monthly", 3, 4.0)]


def test_accounts_are_never_mixed():
    assert _found([_pay(date(2026, 10, 5), account_id=1), _pay(date(2026, 11, 5), account_id=2)]) == []


# --- Arrêt, identifiant ---

def test_a_stopped_series_is_not_proposed():
    old = [_pay(p.day - timedelta(days=92)) for p in _monthly([13.49] * 4)]
    assert _found(old) == []


def test_key_does_not_change_with_the_next_payment():
    payments = _monthly([13.49] * 4)
    assert find_series(payments[:-1], TODAY)[0].key == find_series(payments, TODAY)[0].key


# --- Refus ---

def _series(label: str = "NETFLIX.COM", amount: float = 13.49, **values) -> Series:
    [found] = find_series([_pay(p.day, amount, label, **values) for p in _monthly([amount] * 3)], TODAY)
    return found


@pytest.mark.parametrize(("refusal", "expected"), [
    (Refusal(1, "NETFLIX.COM 4412", 12.99), True),
    (Refusal(1, "NETFLIX.COM", 45.0), False),
    (Refusal(1, "SPOTIFY", 13.49), False),
    (Refusal(2, "NETFLIX.COM", 13.49), False),
])
def test_refusal_holds_for_the_same_label_and_a_close_amount(refusal, expected):
    assert is_refused(_series(), [refusal]) is expected


def test_a_series_that_continues_a_refused_one_stays_refused():
    [found] = find_series([*(_pay(p.day, ignored=True) for p in _monthly([13.49] * 4)[:3]), _pay(date(2026, 11, 5), 16.5)], TODAY)
    assert is_refused(found, [])


# --- Récurrence existante ---

def _rule(name: str = "Netflix", amount: float = 13.49, **values) -> KnownRule:
    return KnownRule(values.pop("account_id", 1), name, amount, values.pop("currency", "EUR"),
                     values.pop("frequency", "monthly"), values.pop("day", 20), **values)


@pytest.mark.parametrize(("rule", "expected"), [
    (_rule(), True),
    (_rule(amount=9.99, is_active=False), True),  # en pause, ancien prix
    (_rule(account_id=2), True),  # compte changé
    (_rule(amount=60.0), False),
    (_rule("Loyer", 13.49, day=4), True),  # libellé inconnu : même montant, même jour
    (_rule("Loyer", 13.49, day=20), False),
    (_rule("Loyer", 13.49, day=4, frequency="yearly"), False),
    (_rule("Spotify", 13.49, day=5, labels=("spotify",)), False),  # son propre libellé est connu
    (_rule("Vidéo", 13.49, labels=("netflix com",)), True),
    (_rule("Netflix", 13.49, labels=("prlv video",)), True),  # la banque a changé de libellé
    (_rule("Netflix famille", 13.49), True),
    (_rule("Netflix famille", 30.0), False),
])
def test_what_a_recurring_transaction_already_covers(rule, expected):
    assert is_covered(_series(), rule) is expected


def test_another_price_under_a_confirmed_label_is_another_subscription():
    rule = _rule("APPLE.COM/BILL", 2.99, labels=("apple com bill",))
    assert is_covered(_series("APPLE.COM/BILL", 4.99), rule) is False


def test_rule_in_account_currency_is_compared_with_the_debit():
    assert is_covered(_series(currency="USD", debit=12.0), _rule(amount=12.0)) is True


# --- Virement interne non relié ---

def test_a_credit_on_another_account_for_the_last_two_payments_is_a_transfer():
    series = _series("VIREMENT LIVRET")
    last_two = {p.id for p in series.payments[-2:]}
    assert is_mirrored(series, lambda p: p.id in last_two) is True
    assert is_mirrored(series, lambda p: p.id == series.last.id) is False


# --- Nom affiché ---

@pytest.mark.parametrize(("label", "name"), [
    ("PRLV SEPA DEEZER 4403", "DEEZER"),
    ("NETFLIX.COM 4412", "NETFLIX.COM"),
    ("MATMUT ROUEN 3056551 Prélèvement SEPA", "MATMUT ROUEN"),
    ("CARTE 05/11 DISNEY+", "DISNEY+"),
    ("Salle de sport", "Salle de sport"),
    ("PRLV SEPA 1337", "PRLV SEPA 1337"),  # rien d'autre à montrer
])
def test_display_name_drops_references_and_bank_words(label, name):
    assert display_name(label) == name


# --- Échéancier de la récurrence créée ---

@pytest.mark.parametrize(("days", "expected"), [
    ([date(2026, 9, 5), date(2026, 10, 5), date(2026, 11, 3)], (date(2026, 11, 5), 5)),  # avancé d'un week-end
    ([date(2026, 9, 1), date(2026, 10, 1), date(2026, 10, 30)], (date(2026, 11, 1), 1)),
    ([date(2026, 9, 18), date(2026, 10, 18), date(2026, 11, 16)], (date(2026, 12, 18), 18)),  # payé avant l'échéance : la suivante
    ([date(2026, 4, 12), date(2026, 7, 12), date(2026, 10, 14)], (date(2026, 10, 12), 12)),
    ([date(2025, 3, 2), date(2026, 3, 4)], (date(2026, 3, 4), 4)),
])
def test_schedule_starts_at_the_last_paid_due_date(days, expected):
    [found] = find_series([_pay(d) for d in days], TODAY)
    assert schedule(found, TODAY) == expected
