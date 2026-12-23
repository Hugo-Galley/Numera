"""Où chercher le logo d'un titre : candidats par ordre de préférence, sans réseau ni base."""
import pytest

from app.domain.company_logos import logo_candidates


@pytest.mark.parametrize(("ticker", "name", "isin", "expected"), [
    ("ZZZ.PA", "Société Inconnue", "FR0000000001", [("isin", "FR0000000001"), ("symbol", "ZZZ.PA"), ("symbol", "ZZZ")]),
    ("FR0000000001", "", "", [("isin", "FR0000000001"), ("symbol", "FR0000000001")]),
    ("BTC-EUR", "Bitcoin EUR", "", [("coin", "btc"), ("coin_alt", "btc"), ("symbol", "BTC-EUR")]),
    ("", "Ethereum", "", [("coin", "eth"), ("coin_alt", "eth")]),
    ("DCAM.PA", "Amundi PEA Monde", "", [("symbol", "AMUN.PA"), ("symbol", "CW8.PA"), ("symbol", "DCAM.PA"), ("symbol", "DCAM")]),
    ("0P0000XXXX", "Fonds Comgest Monde", "", [("favicon", "comgest.com")]),
    ("", "ORANGE SA", "", [("symbol", "ORA.PA")]),
    ("", "Nestlé", "", [("symbol", "NESN.SW")]),
    ("", "HERMÈS", "", [("symbol", "RMS.PA")]),
])
def test_candidates_by_preference(ticker, name, isin, expected):
    assert logo_candidates(ticker, name, isin) == expected


@pytest.mark.parametrize("name", ["Boulangerie du Coin", "Cabinet du docteur Martin", ""])
def test_a_name_without_known_company_asks_nobody(name):
    """Un marchand ordinaire n'est jamais transmis : aucune source à interroger."""
    assert logo_candidates("", name, "") == []


@pytest.mark.parametrize("ticker", ["../../x", "A/B", "http://evil", "A" * 40, "A?x=1", "A B"])
def test_a_malformed_ticker_is_never_a_source(ticker):
    assert logo_candidates(ticker, "", "") == []
