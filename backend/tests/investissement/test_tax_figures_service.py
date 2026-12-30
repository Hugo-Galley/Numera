"""Actualisation quotidienne des chiffres fiscaux : stockage par année, panne d'une source, effet sur les écrans."""
import json
from datetime import timedelta

import httpx
import pytest

from app.core import circuit_breaker
from app.db.system_settings import get_setting, set_setting
from app.domain.tax_rules import rules_for
from app.integrations import tax_sources
from app.models.account import Account
from app.services.investissement import tax_figures
from tests.clock import FROZEN_NOW

pytestmark = [pytest.mark.usefixtures("frozen_clock"), pytest.mark.anyio]
YEAR = FROZEN_NOW.year
LIVRET = "<dc:date>modified 2026-08-01</dc:date> Le montant maximum d'épargne inscrit sur le livret A est de 30 000 € . Le taux d'intérêt annuel du livret A est de 2,4 % ."
LDDS = "<dc:date>modified 2026-08-01</dc:date> Le plafond du LDDS est de 13 000 € ."


@pytest.fixture
def sources(monkeypatch):
    """Sources simulées : adresse (fin) -> réponse ; toute autre adresse répond 503. `calls` compte les appels."""
    state = {"pages": {"F2365.xml": LIVRET}, "calls": 0}

    def answer(request: httpx.Request) -> httpx.Response:
        state["calls"] += 1
        page = next((body for end, body in state["pages"].items() if request.url.path.endswith(end)), None)
        return httpx.Response(200, text=page) if page is not None else httpx.Response(503)

    monkeypatch.setattr(tax_sources, "TRANSPORT", httpx.MockTransport(answer))
    return state


async def test_refresh_stores_the_official_figures_and_the_rules_follow(db_session, sources):
    await tax_figures.refresh_tax_figures(db_session)
    rules = tax_figures.current_rules(db_session, YEAR)
    assert rules.livret_a_ceiling == 30_000.0
    assert rules.livret_a_rate == pytest.approx(0.024)
    assert rules.ldds_ceiling == rules_for(YEAR).ldds_ceiling  # source en panne : valeur intégrée


async def test_a_source_that_fails_later_never_erases_a_known_figure(db_session, sources):
    await tax_figures.refresh_tax_figures(db_session)
    sources["pages"] = {"F2368.xml": LDDS}
    circuit_breaker.reset_all()  # le lendemain : les coupures de la veille sont levées
    await tax_figures.refresh_tax_figures(db_session, force=True)
    rules = tax_figures.current_rules(db_session, YEAR)
    assert (rules.livret_a_ceiling, rules.ldds_ceiling) == (30_000.0, 13_000.0)


async def test_refresh_runs_once_a_day(db_session, sources):
    await tax_figures.refresh_tax_figures(db_session)
    calls = sources["calls"]
    await tax_figures.refresh_tax_figures(db_session)
    assert sources["calls"] == calls


async def test_everything_down_stores_nothing_and_does_not_raise(db_session, sources):
    sources["pages"] = {}
    await tax_figures.refresh_tax_figures(db_session)
    assert get_setting(db_session, f"tax_figures.{YEAR}") is None
    assert tax_figures.current_rules(db_session, YEAR) == rules_for(YEAR)


async def test_figures_are_kept_per_year(db_session, sources):
    await tax_figures.refresh_tax_figures(db_session)
    assert tax_figures.current_rules(db_session, YEAR - 1) == rules_for(YEAR - 1)


def test_unreadable_storage_falls_back_to_the_built_in_rules(db_session):
    set_setting(db_session, f"tax_figures.{YEAR}", "{oups")
    assert tax_figures.current_rules(db_session, YEAR) == rules_for(YEAR)


def _store(db, **values):
    figures = {k: {"value": v, "source": "service_public", "url": "https://exemple", "published": "2026-08-01"} for k, v in values.items()}
    set_setting(db, f"tax_figures.{YEAR}", json.dumps({"checked_at": FROZEN_NOW.isoformat(), "figures": figures}))
    db.commit()


def test_overview_uses_and_describes_the_live_figures(client, db_session):
    account = client.post("/accounts", json={"name": "Livret A", "type": "epargne", "currency": "EUR", "tax_wrapper": "livret_a"}).json()
    assert db_session.get(Account, account["id"]) is not None
    _store(db_session, livret_a_ceiling=30_000.0, livret_a_rate=0.024)
    body = client.get("/tax/overview").json()
    assert body["wrappers"][0]["ceiling"] == 30_000.0
    assert body["wrappers"][0]["rate"] == pytest.approx(0.024)
    figures = {f["key"]: f for f in body["rules"]["figures"]}
    assert figures["livret_a_ceiling"]["official"] is True
    assert figures["livret_a_ceiling"]["url"] == "https://exemple"
    assert figures["ldds_ceiling"]["official"] is False
    assert body["rules"]["checked_at"] == FROZEN_NOW.date().isoformat()


def test_simulators_and_report_use_the_live_flat_tax(client, db_session):
    _store(db_session, social_levies_rate=0.2, income_tax_flat_rate=0.128)
    result = client.get("/analytics/buy-or-rent", params={"price": 250000, "down_payment": 50000, "monthly_rent": 900}).json()
    assert result["assumptions"]["tax_pct"] == 32.8
    assert client.get("/tax/annual-report").json()["pfu_rate_gains"] == pytest.approx(0.328)


def test_next_key_date_is_the_closest_one(client):
    opened = (FROZEN_NOW - timedelta(days=4 * 365)).date()
    client.post("/accounts", json={"name": "AV", "type": "assurance_vie", "currency": "EUR", "tax_wrapper": "assurance_vie", "opened_at": opened.isoformat()})
    pea = client.post("/accounts", json={"name": "PEA", "type": "investissement", "currency": "EUR", "tax_wrapper": "pea", "opened_at": opened.isoformat()}).json()
    body = client.get("/tax/overview").json()
    assert body["next_key_date"] == {
        "date": opened.replace(year=opened.year + 5).isoformat(), "event": "pea_milestone", "account_id": pea["id"], "account_name": "PEA",
    }


def test_no_key_date_without_wrapper(client):
    assert client.get("/tax/overview").json()["next_key_date"] is None
