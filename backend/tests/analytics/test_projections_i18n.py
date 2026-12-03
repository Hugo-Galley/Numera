"""Libellés par défaut des projections dans la langue de l'interface."""
import pytest

from app.core.i18n import set_language


@pytest.fixture(autouse=True)
def _reset_language():
    set_language("fr")
    yield
    set_language("fr")


def test_unnamed_forecast_event_label_follows_language():
    # Événement ponctuel enregistré sans libellé : le nom par défaut suit la langue (le libellé saisi, jamais)
    from app.domain.projections import parse_events

    events = '[{"year": 2030, "amount": 1000}, {"year": 2031, "amount": 5, "label": "Héritage"}]'
    assert parse_events(events)[2030][0]["label"] == "Événement"
    set_language("en")
    assert parse_events(events)[2030][0]["label"] == "Event"
    assert parse_events(events)[2031][0]["label"] == "Héritage"
