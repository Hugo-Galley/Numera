"""Taux des flux : au jour de chaque montant, sans réseau inutile ni écriture depuis une lecture."""
from datetime import date, datetime, timedelta

import pytest

from app.core.sync_bridge import run_async
from app.domain.currency import FlowRates
from app.integrations import currency
from app.models.account import Account
from app.models.exchange_rate import HistoricalExchangeRate
from app.models.transaction import Transaction
from app.services.comptes import exchange_rates

pytestmark = pytest.mark.usefixtures("frozen_clock")

NOVEMBER = (datetime(2026, 11, 1), datetime(2026, 11, 17))


@pytest.fixture
def calls(monkeypatch):
    """Série simulée : 1 € = 2 $ chaque jour demandé ; liste des périodes demandées au réseau."""
    asked: list[tuple[date, date]] = []

    async def series(start, end, _currency):
        asked.append((start, end))
        return {start + timedelta(days=i): 2.0 for i in range((end - start).days + 1)}

    monkeypatch.setattr(exchange_rates, "fetch_rate_series", series)
    return asked


def _account(db_session, code: str, **extra) -> Account:
    account = Account(name=code, type="courant", currency=code, **extra)
    db_session.add(account)
    db_session.flush()
    db_session.add(Transaction(account_id=account.id, date=datetime(2026, 10, 5), month_label="2026-10", type="Sortie", merchant="X",
                               amount=10, original_amount=10, currency=code, running_balance=0))
    db_session.commit()
    return account


def test_each_amount_uses_the_last_known_rate_of_its_day():
    fx = FlowRates("EUR", {"USD": 1.0}, {"USD": {date(2026, 3, 6): 2.0, date(2026, 3, 9): 4.0}})

    assert fx.convert(8, "USD", "2026-03-06") == 4
    assert fx.convert(8, "USD", date(2026, 3, 8)) == 4  # week-end : taux du vendredi
    assert fx.convert(8, "USD", "2026-03-09T10:00:00") == 2
    assert fx.convert(8, "USD", "2026-03-01") == 8  # avant la série : taux courant
    assert fx.convert(8, "USD", "2026-06-30") == 8  # dernier taux trop ancien : taux courant
    assert fx.convert(8, "SEK", "2026-03-06") == 0  # aucun taux : exclu, jamais au pair
    assert fx.convert(8, "EUR", None) == 8


def test_an_account_view_never_converts(db_session, calls):
    account = _account(db_session, "USD")

    fx = run_async(exchange_rates.flow_rates(db_session, *NOVEMBER, account.id))

    assert (fx.currency, fx.convert(10, "USD", "2026-10-05"), calls) == ("USD", 10, [])


def test_accounts_in_euros_ask_for_no_rate(db_session, calls):
    _account(db_session, "EUR")
    _account(db_session, "USD", held_for="Papa")

    run_async(exchange_rates.flow_rates(db_session, *NOVEMBER))

    assert calls == []


def test_reading_does_not_write_and_the_background_task_does(db_session, fresh_db, calls):
    _account(db_session, "USD")

    def stored() -> int:
        with fresh_db() as s:
            return s.query(HistoricalExchangeRate).count()

    fx = run_async(exchange_rates.flow_rates(db_session, *NOVEMBER))
    assert fx.convert(10, "USD", "2026-11-03") == 5
    assert (stored(), len(calls)) == (0, 1)

    run_async(exchange_rates.refresh_flow_rates(db_session))
    assert stored() > 40  # du 5 octobre (moins la marge) à aujourd'hui
    calls.clear()
    run_async(exchange_rates.flow_rates(db_session, *NOVEMBER))
    run_async(exchange_rates.refresh_flow_rates(db_session))
    assert calls == []


def test_isolated_rates_do_not_pass_for_a_complete_series(db_session, calls):
    """Un taux au premier et au dernier jour (opérations converties une à une) : les jours manquants sont demandés."""
    for day in (date(2026, 3, 1), date(2026, 3, 31)):
        db_session.add(HistoricalExchangeRate(date=day, currency="USD", rate=3.0))
    db_session.commit()

    rates = run_async(exchange_rates.preload_historical_rates(db_session, "USD", date(2026, 3, 1), date(2026, 3, 31)))

    assert len(calls) == 1
    assert (rates[date(2026, 3, 1)], rates[date(2026, 3, 15)], rates[date(2026, 3, 31)]) == (3.0, 2.0, 3.0)


def test_a_series_is_fetched_once_for_all_the_routes_of_a_page(monkeypatch):
    requests: list[str] = []

    class Response:
        status_code = 200

        def json(self):
            return {"rates": {"2026-03-02": {"USD": 1.1}, "2026-04-01": {"USD": 1.2}}}

    class Client:
        def __init__(self, **_options):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_exc):
            return None

        async def get(self, url, params):
            requests.append(url)
            return Response()

    monkeypatch.setattr(currency.httpx, "AsyncClient", Client)
    currency.reset_state()
    try:
        whole = run_async(currency.fetch_rate_series(date(2026, 1, 1), date(2026, 4, 30), "USD"))
        march = run_async(currency.fetch_rate_series(date(2026, 3, 1), date(2026, 3, 31), "USD"))
    finally:
        currency.reset_state()

    assert (len(whole), march, len(requests)) == (2, {date(2026, 3, 2): 1.1}, 1)


@pytest.mark.parametrize("path", ["/analytics/budget?month=11&year=2026", "/analytics/kpi-history?months_count=24",
                                  "/analytics/timeseries?year=2026", "/analytics/sankey?month=11&year=2026"])
def test_number_of_queries_does_not_follow_the_number_of_days(client, db_session, measure_queries, calls, path):
    """Regrouper par jour ajoute des lignes, jamais des requêtes : 1 200 opérations en dollars sur un an."""
    account = _account(db_session, "USD")
    _, before = measure_queries(lambda: client.get(path))
    db_session.add_all([
        Transaction(account_id=account.id, date=datetime(2025, 12, 1) + timedelta(hours=7 * i), month_label="x", type="Sortie",
                    merchant=f"M{i % 40}", amount=1, original_amount=1, currency="USD", running_balance=0) for i in range(1200)])
    db_session.commit()

    response, after = measure_queries(lambda: client.get(path))

    assert response.status_code == 200
    assert after <= before + 2
