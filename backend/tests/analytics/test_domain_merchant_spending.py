"""Dépenses par marchand : recherche tolérante, paiements d'abonnement et résumé (calcul pur)."""
from datetime import date

import pytest

from app.domain.merchant_spending import Purchase, is_subscription, matches, purchase_summary


def _purchase(name, day, amount, labels=()):
    return Purchase(name, (name, *labels), day, amount, False)


@pytest.mark.parametrize("query", ["mcdo", "McDonald's", "mc do", "MCDONALDS PARIS", " Mcdo "])
def test_search_ignores_case_accents_spaces_and_punctuation(query):
    assert matches(_purchase("McDonald’s", "2026-01-01", 5.0, ("CB MCDONALDS PARIS 12",)), query)


def test_search_on_accents_and_misses():
    assert matches(_purchase("Café Zoé", "2026-01-01", 5.0), "cafe zoe")
    assert not matches(_purchase("Café Zoé", "2026-01-01", 5.0), "mcdo")
    assert matches(_purchase("Café Zoé", "2026-01-01", 5.0), " ' ")  # rien à chercher : tout correspond


def test_subscription_payment():
    kinds = {1: "subscriptions", 2: "other"}
    assert is_subscription(1, None, kinds)
    assert is_subscription(None, "abonnement", kinds)
    assert not is_subscription(None, None, kinds)
    assert not is_subscription(2, "abonnement", kinds)  # type choisi pour la récurrence : il l'emporte


def test_summary_of_purchases():
    rows = [_purchase("McDo", "2026-03-02", 12.0), _purchase("McDo", "2025-01-05", 8.0), _purchase("McDo Lyon", "2026-02-01", 10.0)]
    assert purchase_summary(rows) == {
        "merchants": 2, "purchases": 3, "average_purchase": 10.0,
        "first_purchase": date(2025, 1, 5), "last_purchase": date(2026, 3, 2),
    }
    assert purchase_summary([]) == {
        "merchants": 0, "purchases": 0, "average_purchase": None, "first_purchase": None, "last_purchase": None}
