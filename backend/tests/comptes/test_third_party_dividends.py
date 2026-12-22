"""Dividende d'une position partagée avec un tiers : compté au prorata de mes parts, comme sa valeur."""
from datetime import timedelta
from types import SimpleNamespace

import pytest

from app.domain.dividends import own_dividends, owned_shares
from app.domain.holdings import owned_share
from tests.clock import FROZEN_NOW
from tests.comptes.test_third_party_holdings import _give, _shared_account, offline_market  # noqa: F401 (fixture)

pytestmark = pytest.mark.usefixtures("frozen_clock")


def _dividend(client, account_id, ticker, amount, **extra):
    resp = client.post("/investment-transactions", json={
        "account_id": account_id, "date": (FROZEN_NOW - timedelta(days=30)).isoformat(), "type": "dividende",
        "amount": amount, "ticker": ticker, **extra})
    assert resp.status_code == 201, resp.text


def _get(client, path, **params):
    resp = client.get(path, params=params)
    assert resp.status_code == 200, resp.text
    return resp.json()


@pytest.mark.parametrize(("quantity", "held_for", "held_for_quantity", "share"), [
    (40, None, None, 1.0), (40, "Maman", None, 0.0), (40, "Maman", 10, 0.75), (40, "Maman", 50, 0.0), (0, None, None, 1.0), (0, "Maman", 10, 0.0),
])
def test_owned_share_of_a_position(quantity, held_for, held_for_quantity, share):
    assert owned_share(quantity, held_for, held_for_quantity) == share


def test_own_dividends_scale_shared_lines_and_drop_the_others():
    from app.domain.dividends import DividendRow

    holdings = [SimpleNamespace(account_id=1, ticker="BNP.PA", quantity=40, held_for="Maman", held_for_quantity=10),
                SimpleNamespace(account_id=1, ticker="CS.PA", quantity=10, held_for="Maman", held_for_quantity=None)]
    rows = [DividendRow(tx=SimpleNamespace(account_id=1, ticker=ticker), net_eur=100.0, tax_eur=20.0) for ticker in ("bnp.pa", "CS.PA", None, "SOLD")]

    mine = own_dividends(rows, owned_shares(holdings))

    # Sans titre, ou titre qui n'est plus détenu : rien n'indique un tiers, le dividende est à soi
    assert [(r.tx.ticker, r.net_eur, r.tax_eur) for r in mine] == [("bnp.pa", 75.0, 15.0), (None, 100.0, 20.0), ("SOLD", 100.0, 20.0)]


@pytest.fixture
def shared(client, db_session):
    """BNP : 40 parts dont 10 à Maman, dividende 100 (retenue 20) ; AXA : tout à Maman, dividende 50."""
    account_id = _shared_account(client, db_session)
    _give(client, db_session, account_id, "BNP.PA", quantity=10)
    _give(client, db_session, account_id, "CS.PA")
    _dividend(client, account_id, "BNP.PA", 100, withholding_tax=20)
    _dividend(client, account_id, "CS.PA", 50)
    return account_id


@pytest.mark.parametrize("by_account", [False, True])
def test_dividend_summary_counts_only_my_share(client, shared, by_account):
    data = _get(client, "/analytics/dividends", **({"account_id": shared} if by_account else {}))

    assert (data["totals"]["net_eur"], data["totals"]["withholding_eur"], data["totals"]["last_12m_eur"]) == (75, 15, 75)
    assert [(t["ticker"], t["total_eur"]) for t in data["by_ticker"]] == [("BNP.PA", 75)]
    # Rendement sur mes 30 parts : 75 / (30 × 20) et 75 / (30 × 30), comme sur les 40 parts entières
    assert (data["by_ticker"][0]["yield_on_cost_pct"], data["by_ticker"][0]["current_yield_pct"]) == (12.5, 8.33)


def test_overviews_count_only_my_share_of_dividends(client, shared):
    overview = _get(client, "/analytics/portfolio")
    item = _get(client, "/analytics/investments")["items"][0]

    assert (overview["dividends_eur"], overview["dividends_12m_eur"]) == (75, 75)
    assert item["dividends_eur"] == 75


def test_account_and_position_still_show_the_whole_dividend(client, shared):
    """La page du compte et la ligne de position montrent la position entière (valeur, coût, dividendes)."""
    assert _get(client, f"/analytics/portfolio/{shared}")["dividends_eur"] == 150
    holding = next(h for h in _get(client, "/holdings", account_id=shared) if h["ticker"] == "BNP.PA")
    assert (holding["current_value_eur"], holding["dividends_received_eur"]) == (1200, 100)
