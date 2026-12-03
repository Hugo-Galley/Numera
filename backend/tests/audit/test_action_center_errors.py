"""Centre d'Actions : une règle en échec est journalisée avec sa trace et sa transaction annulée ; une panne
générale renvoie un message générique, jamais le texte brut de l'exception."""
import asyncio
import logging

import pytest

from app.core.errors import InternalError
from app.services import audit
from app.services.audit import Rule


def test_failing_rule_is_logged_with_traceback_and_rolled_back(db_session, monkeypatch, caplog):
    rolled_back: list[bool] = []
    original = db_session.rollback

    def rollback():
        rolled_back.append(True)
        original()

    monkeypatch.setattr(db_session, "rollback", rollback)

    def boom(_ctx):
        raise RuntimeError("règle cassée")

    monkeypatch.setattr(audit, "RULES", [Rule("boom", boom)])
    with caplog.at_level(logging.WARNING):
        result = asyncio.run(audit.compute_action_center(db_session))

    assert result.actions == []
    record = next(r for r in caplog.records if "boom" in r.getMessage())
    assert record.exc_info is not None  # trace complète (logger.exception)
    assert rolled_back == [True]


def test_unexpected_failure_hides_the_raw_message(db_session, monkeypatch):
    def broken_summary(*_args, **_kwargs):
        raise RuntimeError("SELECT secret FROM table")

    monkeypatch.setattr(audit, "RULES", [])
    monkeypatch.setattr(audit, "_summary", broken_summary)
    with pytest.raises(InternalError) as exc_info:
        asyncio.run(audit.compute_action_center(db_session))
    assert "SELECT" not in str(exc_info.value.to_content())
