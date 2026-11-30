"""Conversion en EUR : une seule fonction (`domain/currency.py`), jamais de repli au pair pour une devise sans taux."""
import pytest

from app.domain.currency import convert, eur_or_none, sum_eur, to_eur

RATES = {"EUR": 1.0, "USD": 1.25, "GBP": 0.8}


def test_eur_passes_through():
    assert to_eur(100.0, "EUR", {}) == 100.0
    assert to_eur(100.0, None, {}) == 100.0
    assert to_eur(100.0, "eur", {}) == 100.0


def test_known_currency_divides_by_rate():
    assert to_eur(125.0, "USD", RATES) == pytest.approx(100.0)
    assert to_eur(80.0, "gbp", RATES) == pytest.approx(100.0)


def test_missing_rate_is_never_counted_at_par():
    assert eur_or_none(100.0, "SEK", RATES) is None
    assert eur_or_none(100.0, "USD", {"USD": 0.0}) is None
    assert to_eur(100.0, "SEK", RATES) == 0.0  # exclu des totaux en EUR (et journalisé), jamais 100


def test_sum_eur_accepts_pairs_or_mapping():
    assert sum_eur([("EUR", 10.0), ("USD", 125.0)], RATES) == pytest.approx(110.0)
    assert sum_eur({"EUR": 10.0, "SEK": 99.0}, RATES) == pytest.approx(10.0)


def test_convert_crosses_through_eur():
    assert convert(125.0, "USD", "GBP", RATES) == pytest.approx(80.0)
    assert convert(50.0, "EUR", "EUR", {}) == 50.0
    assert convert(10.0, "SEK", "EUR", RATES) == 0.0


def test_rate_on_uses_last_known_rate():
    from datetime import date

    from app.domain.currency import rate_on
    series = {date(2026, 3, 1): 2.0, date(2026, 3, 5): 2.5}
    assert rate_on(series, date(2026, 3, 5)) == 2.5
    assert rate_on(series, date(2026, 3, 4)) == 2.0
    assert rate_on(series, date(2026, 2, 28)) is None
