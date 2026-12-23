"""Sens d'un mouvement bancaire sur un compte titres d'après son libellé : mots entiers, accents et pluriels compris."""
from types import SimpleNamespace

import pytest

from app.domain.portfolio import regular_flow_direction


def _direction(tx_type, merchant):
    return regular_flow_direction(SimpleNamespace(type=tx_type, merchant=merchant, category=None, amount=100.0))


@pytest.mark.parametrize("merchant", ["RACHAT PARTIEL", "Rachats programmés", "rachat total", "RETRAIT", "Taxi", None])
def test_a_withdrawal_is_not_mistaken_for_a_fee(merchant):
    assert _direction("Sortie", merchant) == -1


@pytest.mark.parametrize("merchant", [
    "ACHAT CW8", "Achats ETF", "FRAIS DE GESTION", "Frais/rachat", "Commissions", "commission de courtage", "TAXE FTT", "Taxes", "tax",
])
def test_purchases_and_fees_are_not_external_flows(merchant):
    assert _direction("Sortie", merchant) == 0


@pytest.mark.parametrize(("merchant", "direction"), [
    ("VENTE CW8", -1), ("Ventes titres", -1), ("Virement Aventer", 1), ("Dividende Apple", 0), ("DIVIDENDES", 0), ("VERSEMENT", 1),
])
def test_income_labels_match_whole_words(merchant, direction):
    assert _direction("Entree", merchant) == direction


def test_a_life_insurance_buyback_lowers_the_invested_capital(client):
    """Point zéro 10 000, rachat de 2000, relevé 8500 : investi 8000, gain 500 (et non −1500)."""
    account_id = client.post("/accounts", json={"name": "AV", "type": "assurance_vie", "currency": "EUR"}).json()["id"]
    client.post("/balance-snapshots/set-zero-point", json={"account_id": account_id, "date": "2026-01-01T00:00:00", "current_value": 10000})
    client.post("/transactions", json={"account_id": account_id, "date": "2026-03-01T00:00:00", "type": "Sortie", "amount": 2000,
                                       "merchant": "RACHAT PARTIEL"})
    client.post("/balance-snapshots", json={"account_id": account_id, "date": "2026-11-01T00:00:00", "current_value": 8500})

    totals = client.get(f"/analytics/investments/{account_id}").json()["totals"]

    assert (totals["net_invested"], totals["gain_eur"]) == (8000, 500)
