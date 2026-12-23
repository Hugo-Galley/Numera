"""Récurrences et aides : deux générations simultanées ne créent qu'une opération, et aucun appel réseau verrou tenu."""
import asyncio
import contextlib
import sqlite3
import threading
from collections.abc import Callable
from datetime import date, datetime

import pytest

from app.core.sync_bridge import run_async
from app.models.account import Account
from app.models.benefit import Benefit
from app.models.investment_transaction import InvestmentTransaction
from app.models.recurring_transaction import RecurringTransaction
from app.models.transaction import Transaction
from app.repositories.budget import benefits as benefits_repo
from app.services.budget.benefit_generation import generate_benefit_transactions
from app.services.budget.recurring import generate_recurring_transactions
from app.services.comptes import exchange_rates
from app.services.investissement.market import quotes as market_quotes

pytestmark = pytest.mark.usefixtures("frozen_clock")

DUE = datetime(2026, 11, 16)


def _account(db, name: str, type_: str = "courant", currency: str = "EUR") -> Account:
    account = Account(name=name, type=type_, currency=currency, active=True)
    db.add(account)
    db.flush()
    return account


def _rule(db, account: Account, **extra) -> RecurringTransaction:
    values = {"account_id": account.id, "name": "DCA", "type": "Sortie", "amount": 100.0, "currency": "EUR", "frequency": "monthly",
              "day_of_month": DUE.day, "start_date": DUE, "is_active": True, "auto_generate": True}
    rule = RecurringTransaction(**{**values, **extra})
    db.add(rule)
    db.commit()
    return rule


def _twice(run: Callable[[], None]) -> None:
    threads = [threading.Thread(target=run) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)


def _together() -> Callable[[], None]:
    """Fait se croiser deux générations : chacune attend l'autre (au plus une seconde) au point d'appel."""
    barrier = threading.Barrier(2)

    def wait() -> None:
        with contextlib.suppress(threading.BrokenBarrierError):  # rompue : l'autre attend le verrou, c'est voulu
            barrier.wait(timeout=1)

    return wait


def _quote_after(wait: Callable[[], None]):
    async def quotes(symbols, db=None):
        wait()
        return {s: {"price": 50.0, "currency": "EUR"} for s in symbols}

    return quotes


def _generate(fresh_db, generated: list[int]) -> Callable[[], None]:
    def run() -> None:
        with fresh_db() as session:
            generated.append(run_async(generate_recurring_transactions(session)))

    return run


def test_simultaneous_generations_create_one_recurring_transaction(db_session, fresh_db, monkeypatch):
    source, dest = _account(db_session, "Courant"), _account(db_session, "CTO", "investissement")
    _rule(db_session, source, ticker="CW8.PA", transfer_to_account_id=dest.id)
    monkeypatch.setattr(market_quotes, "get_market_quotes", _quote_after(_together()))
    generated: list[int] = []

    _twice(_generate(fresh_db, generated))

    with fresh_db() as s:
        assert [t.amount for t in s.query(Transaction)] == [100.0]
        assert [t.quantity for t in s.query(InvestmentTransaction)] == [2.0]
    assert sorted(generated) == [0, 1]


def test_simultaneous_generations_credit_a_deferred_transfer_once(db_session, fresh_db, monkeypatch):
    source, dest = _account(db_session, "Courant"), _account(db_session, "CTO", "investissement")
    rule = _rule(db_session, source, ticker="CW8.PA", transfer_to_account_id=dest.id, transfer_credit_day=16,
                 last_generated_date=DUE)
    db_session.add(Transaction(account_id=source.id, date=datetime(2026, 11, 10), month_label="Novembre", type="Sortie", merchant="DCA",
                               amount=100.0, original_amount=100.0, currency="EUR", running_balance=-100.0,
                               recurring_transaction_id=rule.id, transfer_credit_due=DUE))
    db_session.commit()
    monkeypatch.setattr(market_quotes, "get_market_quotes", _quote_after(_together()))
    generated: list[int] = []

    _twice(_generate(fresh_db, generated))

    with fresh_db() as s:
        assert s.query(InvestmentTransaction).count() == 1
        assert s.query(Transaction).one().transfer_credit_due is None
    assert sorted(generated) == [0, 1]


def test_rule_changed_while_its_price_was_read_is_not_generated_with_the_old_amount(db_session, fresh_db, monkeypatch):
    source, dest = _account(db_session, "Courant"), _account(db_session, "CTO", "investissement")
    rule_id = _rule(db_session, source, ticker="CW8.PA", transfer_to_account_id=dest.id).id

    def user_edits_the_rule() -> None:
        with fresh_db() as s:
            s.get(RecurringTransaction, rule_id).amount = 200.0
            s.commit()

    monkeypatch.setattr(market_quotes, "get_market_quotes", _quote_after(user_edits_the_rule))
    with fresh_db() as s:
        assert run_async(generate_recurring_transactions(s)) == 0
    monkeypatch.setattr(market_quotes, "get_market_quotes", _quote_after(lambda: None))
    with fresh_db() as s:
        assert run_async(generate_recurring_transactions(s)) == 1

    with fresh_db() as s:
        assert [t.amount for t in s.query(Transaction)] == [200.0]


def test_no_network_call_while_the_write_lock_is_held(db_session, fresh_db, monkeypatch):
    """Achat en dollars depuis un compte en livres : cours puis deux taux, et une autre écriture passe à chaque appel."""
    source, dest = _account(db_session, "Courant", currency="GBP"), _account(db_session, "CTO", "investissement", "USD")
    _rule(db_session, source, currency="GBP", ticker="VTI", transfer_to_account_id=dest.id)
    path = str(db_session.get_bind().url.database)
    calls: list[str] = []

    def other_write(call: str) -> None:
        calls.append(call)
        connection = sqlite3.connect(path, timeout=0)
        try:
            connection.execute("INSERT INTO tags(name, archived) VALUES (?, 0)", (f"{call} {len(calls)}",))  # « database is locked » si tenu
            connection.commit()
        finally:
            connection.close()

    async def chart(_client, symbol, _params):
        other_write("cours")
        return {"meta": {"regularMarketPrice": 25.0, "currency": "USD", "symbol": symbol}}

    async def historical(_day, currency):
        other_write("taux")
        return {"USD": 1.2, "GBP": 0.8}[currency]

    async def current(base="EUR"):
        return {"EUR": 1.0, "USD": 1.2, "GBP": 0.8}

    monkeypatch.setattr(market_quotes.yahoo_finance, "fetch_chart", chart)
    monkeypatch.setattr(market_quotes, "get_exchange_rates", current)
    monkeypatch.setattr(exchange_rates, "fetch_historical_rate", historical)

    with fresh_db() as s:
        assert run_async(generate_recurring_transactions(s)) == 1

    assert sorted(calls) == ["cours", "taux", "taux"]
    with fresh_db() as s:
        bought = s.query(InvestmentTransaction).one()
        assert (bought.amount, bought.quantity) == (150.0, 6.0)  # 100 £ = 150 $, soit 6 parts à 25 $


def test_quote_after_an_unusable_price_history_does_not_hold_the_write_lock(db_session, fresh_db, monkeypatch):
    """Échéance passée : l'historique téléchargé est trop ancien, la cotation en direct est demandée ensuite."""
    broker = _account(db_session, "CTO", "investissement")
    _rule(db_session, broker, type="achat", ticker="VTI", start_date=datetime(2026, 11, 10), day_of_month=10)
    path = str(db_session.get_bind().url.database)

    async def chart(_client, symbol, params):
        if "period1" in params:
            old = int(datetime(2026, 9, 1, 12).timestamp())
            return {"meta": {"currency": "EUR"}, "timestamp": [old], "indicators": {"quote": [{"close": [20.0]}]}}
        connection = sqlite3.connect(path, timeout=0)
        try:
            connection.execute("INSERT INTO tags(name, archived) VALUES ('autre', 0)")
            connection.commit()
        finally:
            connection.close()
        return {"meta": {"regularMarketPrice": 25.0, "currency": "EUR", "symbol": symbol}}

    async def current(base="EUR"):
        return {"EUR": 1.0}

    monkeypatch.setattr(market_quotes.yahoo_finance, "fetch_chart", chart)
    monkeypatch.setattr(market_quotes, "get_exchange_rates", current)
    with fresh_db() as s:
        assert run_async(generate_recurring_transactions(s)) == 1
    with fresh_db() as s:
        assert s.query(InvestmentTransaction).one().unit_price == 25.0


def test_simultaneous_generations_create_one_benefit_entry(db_session, fresh_db, monkeypatch):
    account = _account(db_session, "Courant")
    db_session.add(Benefit(name="APL", organization="CAF", amount=180.0, payment_day=5, match_pattern="CAF",
                           account_id=account.id, auto_generate=True))
    db_session.commit()
    wait, matching = _together(), benefits_repo.matching_entries

    def both_reach_this_point(db, benefit, since):
        found = matching(db, benefit, since)
        wait()
        return found

    monkeypatch.setattr(benefits_repo, "matching_entries", both_reach_this_point)
    generated: list[int] = []

    def run() -> None:
        with fresh_db() as session:
            generated.append(generate_benefit_transactions(session, today=date(2026, 11, 5)))

    _twice(run)

    with fresh_db() as s:
        assert [t.amount for t in s.query(Transaction)] == [180.0]
    assert sorted(generated) == [0, 1]


def test_benefit_already_generated_leaves_no_lock_behind(db_session, fresh_db):
    account = _account(db_session, "Courant")
    db_session.add(Benefit(name="APL", organization="CAF", amount=180.0, payment_day=5, match_pattern="CAF",
                           account_id=account.id, auto_generate=True))
    db_session.commit()
    generate_benefit_transactions(db_session, today=date(2026, 11, 5))
    generate_benefit_transactions(db_session, today=date(2026, 11, 6))

    with fresh_db() as other:
        other.add(Account(name="Autre", type="courant", currency="EUR"))
        other.commit()


def test_lifted_deferred_credit_is_committed(db_session, fresh_db):
    """Sortie liée entre-temps : l'échéance levée est enregistrée même si rien d'autre n'est généré."""
    source = _account(db_session, "Courant")
    db_session.add(Transaction(account_id=source.id, date=datetime(2026, 11, 10), month_label="Novembre", type="Sortie", merchant="DCA",
                               amount=100.0, original_amount=100.0, currency="EUR", running_balance=-100.0, is_transfer=True,
                               transfer_credit_due=DUE))
    db_session.commit()

    with fresh_db() as s:
        asyncio.run(generate_recurring_transactions(s))

    with fresh_db() as s:
        assert s.query(Transaction).one().transfer_credit_due is None
