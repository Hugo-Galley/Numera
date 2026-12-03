"""Compte détenu pour un tiers (commit 336beaa9) : ses versements et dividendes restent hors des totaux du budget,
du rapport mensuel, des flux, du bilan annuel et de l'audit.

Chaque cas met côte à côte un compte à moi (versement 100 €, dividende 20 €) et le compte d'un tiers
(versement 500 €, dividende 80 €) : seul le mien doit apparaître."""
import pytest

from tests.comptes.test_third_party_accounts import _dividend, _iso, _securities_account, offline_market  # noqa: F401

pytestmark = pytest.mark.usefixtures("frozen_clock")

NOVEMBER = {"month": 11, "year": 2026}  # FROZEN_NOW : 16 novembre 2026


@pytest.fixture
def accounts(client, db_session):
    mine = _securities_account(client, db_session, "AXA", quantity=10)
    hers = _securities_account(client, db_session, "AXA Maman", held_for="Maman", quantity=40)
    _dividend(client, mine, 20.0)
    _dividend(client, hers, 80.0)
    for account_id, amount in ((mine, 100.0), (hers, 500.0)):
        resp = client.post("/investment-transactions", json={
            "account_id": account_id, "date": _iso(5), "type": "versement", "amount": amount})
        assert resp.status_code == 201, resp.text
    return mine, hers


def test_budget_counts_only_my_deposits_and_dividends(client, accounts):
    """repositories/analytics/budget.py : dividends_by_currency, budget_versements_by_currency."""
    budget = client.get("/analytics/budget", params=NOVEMBER).json()

    assert budget["revenus_totaux"] == pytest.approx(100.0)
    assert budget["interets_totaux"] == pytest.approx(20.0)
    assert budget["patrimoine_net_total"] == pytest.approx(420.0)  # 300 € de titres + 100 € versés + 20 € de dividende


def test_monthly_report_and_money_flow_ignore_third_party(client, accounts):
    """repositories/analytics/reports.py : budget_versements."""
    report = client.get("/analytics/monthly-report", params=NOVEMBER).json()
    flow = client.get("/analytics/money-flow", params=NOVEMBER).json()

    assert report["income"] == pytest.approx(100.0)
    assert report["net_worth"] == pytest.approx(420.0)
    assert flow["income"] == pytest.approx(100.0)
    assert flow["remainder"]["amount"] == pytest.approx(100.0)


def test_sankey_shows_only_my_dividends(client, accounts):
    """repositories/analytics/reports.py : dividend_rows sans compte précisé."""
    sankey = client.get("/analytics/sankey", params=NOVEMBER).json()

    names = [node["name"] for node in sankey["nodes"]]
    dividends = names.index("Dividendes")
    assert [link["value"] for link in sankey["links"] if link["source"] == dividends] == [pytest.approx(20.0)]


def test_sankey_of_the_third_party_account_shows_its_dividends(client, accounts):
    _, hers = accounts
    sankey = client.get("/analytics/sankey", params={**NOVEMBER, "account_id": hers}).json()

    dividends = [node["name"] for node in sankey["nodes"]].index("Dividendes")
    assert [link["value"] for link in sankey["links"] if link["source"] == dividends] == [pytest.approx(80.0)]


def test_wrapped_year_ignores_third_party(client, accounts):
    """repositories/analytics/wrapped.py : dividend_rows."""
    totals = client.get("/analytics/wrapped", params={"year": 2026}).json()["totals"]

    assert totals["dividends"] == pytest.approx(20.0)
    assert totals["income"] == pytest.approx(100.0)
    assert totals["net_worth_end"] == pytest.approx(420.0)


def test_data_audit_counts_and_checks_only_my_accounts(client, accounts):
    """repositories/analytics/audit.py : active_account_count, comptes d'investissement contrôlés."""
    mine, _ = accounts
    audit = client.get("/analytics/audit").json()

    assert audit["summary"]["active_accounts"] == 1
    stale = next(issue for issue in audit["issues"] if issue["id"] == "stale-investment-snapshots")
    assert [sample["id"] for sample in stale["samples"]] == [mine]
    actions = client.get("/analytics/actions").json()["actions"]
    assert next(a for a in actions if a["id"] == "stale-snapshots")["metadata"]["account_ids"] == [mine]


def test_missing_dividend_reminder_ignores_third_party_holdings(client, db_session, accounts, frozen_clock):
    """repositories/analytics/audit.py : dividend_paying_holdings joint au compte et filtre own_account()."""
    from app.models.portfolio_holding import PortfolioHolding

    db_session.query(PortfolioHolding).update({PortfolioHolding.pays_dividends: True})
    db_session.commit()
    frozen_clock.tick(400 * 24 * 3600)  # plus de 13 mois sans dividende pour les deux titres

    ids = [a["id"] for a in client.get("/analytics/actions").json()["actions"]]

    mine, hers = accounts
    assert f"dividend-missing-{mine}-CS.PA" in ids
    assert f"dividend-missing-{hers}-CS.PA" not in ids
