"""Calendrier : le solde du jour est le solde réel, et chaque montant va avec sa devise."""
import pytest

from tests.api_data import account, budget, get, ok, recurring, transaction

pytestmark = pytest.mark.usefixtures("frozen_clock")

NOVEMBER = {"month": 11, "year": 2026}  # FROZEN_NOW : 16 novembre 2026


def _calendar(client, **view):
    calendar = get(client, "/analytics/calendar", **NOVEMBER, **view)
    return calendar["events"], {d["date"]: d["balance"] for d in calendar["daily_balances"]}


def test_archived_account_is_not_in_the_global_balance(client):
    checking, old = account(client), account(client, "Ancien")
    transaction(client, checking, "2026-11-02", "Solde Initial", 100)
    transaction(client, old, "2026-11-02", "Solde Initial", 500)
    recurring(client, old, "VIEIL ABONNEMENT", 30, "2026-11-20")
    ok(client.delete(f"/accounts/{old}"))

    events, balance = _calendar(client)

    assert balance["2026-11-16"] == budget(client)["patrimoine_net_total"] == 100
    assert balance["2026-11-30"] == 100
    assert [e["account_id"] for e in events] == [checking]


@pytest.mark.parametrize("one_account", [True, False])
def test_past_due_date_never_debited_does_not_change_the_balance(client, one_account):
    """Abonnement du 5 jamais prélevé : 1000 € aujourd'hui, et l'échéance du 20 reste prévue."""
    checking = account(client)
    transaction(client, checking, "2026-11-02", "Solde Initial", 1000)
    recurring(client, checking, "SALLE", 50, "2026-11-05")
    recurring(client, checking, "BOX", 30, "2026-11-20")

    events, balance = _calendar(client, **({"account_id": checking} if one_account else {}))

    assert (balance["2026-11-05"], balance["2026-11-16"], balance["2026-11-30"]) == (1000, 1000, 970)
    assert "SALLE" in [e["name"] for e in events]  # toujours affichée


def test_amounts_are_in_the_currency_of_the_account(client):
    """108 $ saisis sur un compte en euros : 100 €, à l'écran comme dans le solde."""
    checking = account(client)
    transaction(client, checking, "2026-11-02", "Solde Initial", 1000)
    transaction(client, checking, "2026-11-03", "Sortie", 108, "AMAZON", currency="USD")
    recurring(client, checking, "GPT", 10.8, "2026-11-20", currency="USD")

    events, balance = _calendar(client)

    shown = {e["name"]: (round(e["amount"], 2), e["currency"]) for e in events}
    assert (shown["AMAZON"], shown["GPT"]) == ((100, "EUR"), (10, "EUR"))
    assert (balance["2026-11-16"], balance["2026-11-30"]) == (900, 890)
