"""Règles pures des positions (sans base)."""
from types import SimpleNamespace

from app.domain.holdings import CostEstimate, is_crypto, is_etf_holding, is_fund, is_trade, normalize_ticker


def test_is_trade():
    assert is_trade("achat", "CW8.PA", 2)
    assert not is_trade("achat", "CW8.PA", None)
    assert not is_trade("achat", None, 2)
    assert not is_trade("dividende", "CW8.PA", 2)


def test_normalize_ticker():
    assert normalize_ticker(" cw8.pa ") == "CW8.PA"


def test_cost_estimate_coverage():
    estimate = CostEstimate(ticker="X", asset_name="X", quantity=10, currency="EUR", current_cost=None, estimate=None,
                            buys=1, bought_quantity=6, sold_quantity=1, first_buy=None)
    assert estimate.coverage == 0.5
    estimate.method = "amounts"
    assert estimate.coverage is None


def test_is_fund_se_lit_sur_le_type_du_titre():
    assert is_fund("ETF", "CW8.PA")
    assert is_fund("MUTUALFUND", "ABC")
    assert is_fund(None, "0P0001HI7F.F")
    assert not is_fund("EQUITY", "CSCO")
    assert not is_fund(None, "CSCO")


def test_is_crypto():
    assert is_crypto("CRYPTOCURRENCY", "BTC-USD")
    assert is_crypto(None, "ETH-EUR")
    assert not is_crypto("EQUITY", "AAPL")


def _profile(ticker="ESE.PA", isin="FR0011550185", aliases='["ESE"]'):
    return SimpleNamespace(ticker=ticker, isin=isin, aliases=aliases)


def test_is_etf_holding():
    assert is_etf_holding("ETF", "XYZ", None, None)
    assert is_etf_holding(None, "ese.pa", None, _profile())
    assert is_etf_holding("UNKNOWN", "ESE", None, _profile())
    assert is_etf_holding(None, "OTHER", "fr0011550185", _profile())
    assert not is_etf_holding(None, "CSCO", None, _profile())  # profil rattaché par erreur
    assert not is_etf_holding("EQUITY", "ESE.PA", None, _profile())  # type connu : il prime
    assert not is_etf_holding(None, "ESE.PA", None, None)


def test_baseline_line_value_prefers_the_eur_price_then_the_converted_cost():
    from app.domain.holdings import baseline_line_value_eur

    # Cours connu en EUR : quantité × cours
    assert baseline_line_value_eur(10, 52.5, 40.0, 1.0) == (525.0, "price")
    # Sans cours : PRU dans la devise de la ligne, converti (1 EUR = 1,25 USD → 100 USD = 80 EUR)
    assert baseline_line_value_eur(3, None, 100.0, 1.25) == (240.0, "cost")
    # Ni cours ni PRU : aucune valeur inventée
    assert baseline_line_value_eur(3, 0.0, None, 1.0) == (0.0, "none")


def test_weights_pct_share_of_each_value_in_the_total():
    from app.domain.holdings import weights_pct

    # 300 + 100 + 600 = 1 000 € ; une position sans valeur pèse 0
    assert weights_pct([300.0, 100.0, None, 600.0]) == [30.0, 10.0, 0.0, 60.0]


def test_weights_pct_without_value_is_zero_everywhere():
    from app.domain.holdings import weights_pct

    assert weights_pct([None, 0.0]) == [0.0, 0.0]
    assert weights_pct([]) == []
