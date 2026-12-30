"""Tâche de fond : une étape qui échoue ne saute pas les suivantes."""

import asyncio

import pytest

from app import main


class _Stop(Exception):
    pass


def _run_one_cycle(monkeypatch):
    calls = {"sleep": 0}

    async def fake_sleep(_):
        calls["sleep"] += 1
        if calls["sleep"] >= 2:  # 1er : attente du démarrage ; 2e : fin du premier passage
            raise _Stop

    monkeypatch.setattr(main.asyncio, "sleep", fake_sleep)
    with pytest.raises(_Stop):
        asyncio.run(main.recurring_transactions_task())


def test_etape_en_echec_ne_saute_pas_les_suivantes(monkeypatch):
    monkeypatch.setattr(main.settings, "DEMO_MODE", False)
    ran: list[str] = []

    class FakeSession:
        def rollback(self):
            ran.append("rollback")

        def close(self):
            pass

    monkeypatch.setattr(main, "SessionLocal", FakeSession)

    async def failing(_db):
        ran.append("recurring")
        raise RuntimeError("boom")

    def ok_sync(name):
        def step(_db):
            ran.append(name)
        return step

    def ok_async(name):
        async def step(_db, **_options):
            ran.append(name)
        return step

    monkeypatch.setattr(main, "generate_recurring_transactions", failing)
    monkeypatch.setattr(main, "check_and_generate_pending_salaries", ok_sync("salaries"))
    monkeypatch.setattr(main, "refresh_flow_rates", ok_async("taux"))
    monkeypatch.setattr(main, "refresh_tax_figures", ok_async("fiscalité"))
    monkeypatch.setattr(main, "reconcile_provisional", ok_sync("aides"))
    monkeypatch.setattr(main, "generate_benefit_transactions", ok_sync("aides-generation"))
    monkeypatch.setattr(main, "rebuild_due_holdings", ok_async("holdings"))
    monkeypatch.setattr(main, "refresh_held_prices", ok_async("prices"))
    monkeypatch.setattr(main, "sync_due_connections", ok_async("crypto"))
    monkeypatch.setattr(main, "run_banking_step", ok_async("banques"))
    monkeypatch.setattr(main, "match_expected", ok_async("reconnues"))
    monkeypatch.setattr(main, "attach_confirmed", ok_async("confirmées"))
    monkeypatch.setattr(main, "resolve_missing_isins", ok_async("isin"))
    monkeypatch.setattr(main, "enrich_diversity", ok_async("diversification"))
    monkeypatch.setattr(main, "refresh_held_etf_profiles", ok_async("etf"))
    monkeypatch.setattr(main, "purge_old_edits", ok_sync("journal"))
    monkeypatch.setattr(main, "run_notifications", ok_async("notifications"))

    _run_one_cycle(monkeypatch)

    assert ran == ["recurring", "rollback", "salaries", "taux", "fiscalité", "aides", "aides-generation", "holdings", "prices", "crypto", "banques", "reconnues", "confirmées", "isin", "diversification", "etf", "journal", "notifications"]


def test_etapes_hors_de_la_boucle_principale(monkeypatch):
    """Le SQL synchrone des étapes ne doit pas figer la boucle de l'API (`/health` compris)."""
    import threading

    monkeypatch.setattr(main.settings, "DEMO_MODE", False)

    class FakeSession:
        def rollback(self):
            pass

        def close(self):
            pass

    monkeypatch.setattr(main, "SessionLocal", FakeSession)
    seen: dict[str, object] = {}

    def sync_step(_db):
        seen["sync_thread"] = threading.current_thread()

    async def async_step(_db, **_options):
        seen["async_thread"] = threading.current_thread()
        seen["async_loop"] = asyncio.get_running_loop()

    for name in ("generate_recurring_transactions", "check_and_generate_pending_salaries", "reconcile_provisional",
                 "generate_benefit_transactions"):
        monkeypatch.setattr(main, name, sync_step)
    for name in ("refresh_flow_rates", "refresh_tax_figures", "rebuild_due_holdings", "refresh_held_prices", "resolve_missing_isins", "enrich_diversity",
                 "refresh_held_etf_profiles", "run_notifications"):
        monkeypatch.setattr(main, name, async_step)

    outer: dict[str, object] = {}

    async def runner():
        outer["loop"] = asyncio.get_running_loop()
        await main.recurring_transactions_task()

    calls = {"sleep": 0}

    async def fake_sleep(_):
        calls["sleep"] += 1
        if calls["sleep"] >= 2:
            raise _Stop

    monkeypatch.setattr(main.asyncio, "sleep", fake_sleep)
    with pytest.raises(_Stop):
        asyncio.run(runner())

    assert seen["sync_thread"] is not threading.main_thread()
    assert seen["async_thread"] is not threading.main_thread()
    assert seen["async_loop"] is not outer["loop"]
