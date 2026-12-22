"""Import d'un relevé : lignes dans une autre devise que le compte (jamais au pair) et frais Revolut."""
import pytest
from sqlalchemy import text

from app.models.transaction import Transaction
from app.services.comptes import exchange_rates

HEADER = "Type,Product,Started Date,Completed Date,Description,Amount,Fee,Currency,State,Balance\n"


def _row(amount, fee="0.00", currency="EUR", label="NYC", hour="09", state="COMPLETED"):
    moment = f"2026-11-05 {hour}:00:00"
    return f"CARD_PAYMENT,Current,{moment},{moment},{label},{amount},{fee},{currency},{state},0\n"


@pytest.fixture
def account_id(client):
    return client.post("/accounts", json={"name": "Revolut", "type": "courant", "currency": "EUR"}).json()["id"]


@pytest.fixture
def usd_rate(monkeypatch):
    """1 € = 1,25 $ le 5 novembre 2026 ; les autres devises n'ont pas de taux."""
    async def rate(day, currency):
        return 1.25 if (day.isoformat(), currency) == ("2026-11-05", "USD") else None

    async def series(start, end, currency):
        return {}

    monkeypatch.setattr(exchange_rates, "fetch_historical_rate", rate)
    monkeypatch.setattr(exchange_rates, "fetch_rate_series", series)


def _post(client, account_id, *rows, route="commit"):
    response = client.post(f"/import/{route}", data={"account_id": str(account_id)},
                           files={"file": ("r.csv", (HEADER + "".join(rows)).encode(), "text/csv")})
    assert response.status_code == 200, response.text
    return response.json()


def _rows(db):
    db.expire_all()
    return [(t.merchant, t.type, t.amount, t.original_amount, t.currency)
            for t in db.query(Transaction).order_by(Transaction.date, Transaction.id)]


def _balance(client, account_id):
    return client.get(f"/accounts/{account_id}").json()["balance"]


def test_foreign_row_is_converted_at_the_rate_of_its_day(client, db_session, account_id, usd_rate):
    preview = _post(client, account_id, _row("-108.00", currency="USD"), route="preview")
    assert (preview["new_rows"], preview["total_out"]) == (1, 86.4)
    assert preview["preview"][0]["Montant"] == "-86.40"
    assert db_session.query(Transaction).count() == 0
    assert _post(client, account_id, _row("-108.00", currency="USD"))["imported"] == 1
    assert _rows(db_session) == [("NYC", "Sortie", 86.4, 108.0, "USD")]
    assert _balance(client, account_id) == -86.4


def test_foreign_row_stays_idempotent_when_the_rate_changes(client, db_session, account_id, usd_rate, monkeypatch):
    _post(client, account_id, _row("-108.00", currency="USD"))
    db_session.execute(text("UPDATE historical_exchange_rates SET rate = 2"))
    db_session.commit()
    assert _post(client, account_id, _row("-108.00", currency="USD"))["imported"] == 0
    assert _post(client, account_id, _row("-108.00", currency="USD"), route="preview")["duplicate_rows"] == 1


@pytest.mark.parametrize("currency", ["SEK", "???"])
def test_foreign_row_without_a_rate_is_refused_with_a_reason(client, db_session, account_id, usd_rate, currency):
    rows = (_row("-108.00", currency=currency), _row("-5.00", label="Pain", hour="10"))
    preview = _post(client, account_id, *rows, route="preview")
    assert (preview["invalid_rows"], preview["new_rows"]) == (1, 1)
    assert currency in preview["preview"][0]["error"]
    body = _post(client, account_id, *rows)
    assert (body["imported"], body["errors"]) == (1, 1)
    assert currency in body["error_details"][0]["reason"]
    assert _balance(client, account_id) == -5


def test_fees_are_imported_as_their_own_expense(client, db_session, account_id):
    rows = (_row("-100.00", "2.00", label="Cash"), _row("500.00", "1.50", label="Topup", hour="10"),
            _row("-9.00", "1.00", label="Refusé", hour="11", state="REVERTED"))
    assert _post(client, account_id, *rows)["imported"] == 4
    assert [r[:3] for r in _rows(db_session)] == [
        ("Cash", "Sortie", 100.0), ("Frais Revolut", "Sortie", 2.0),
        ("Topup", "Entree", 500.0), ("Frais Revolut", "Sortie", 1.5)]
    assert _balance(client, account_id) == 396.5
    assert _post(client, account_id, *rows)["imported"] == 0


def test_fee_alone_or_refunded(client, db_session, account_id):
    _post(client, account_id, _row("0.00", "7.99", label="Abonnement"), _row("0.00", "-7.99", label="Geste", hour="10"))
    assert [r[:3] for r in _rows(db_session)] == [("Frais Revolut", "Sortie", 7.99), ("Frais Revolut", "Entree", 7.99)]


def test_file_imported_before_fees_were_read_only_gains_the_fees(client, db_session, account_id):
    """Relevé importé par une version qui ignorait les frais : le rejouer ajoute les frais, pas l'opération."""
    client.post("/transactions", json={"account_id": account_id, "date": "2026-11-05T09:00:00", "type": "Sortie",
                                       "amount": 100, "merchant": "Cash"})
    assert _post(client, account_id, _row("-100.00", "2.00", label="Cash"))["imported"] == 1
    assert _balance(client, account_id) == -102


def test_foreign_fee_is_converted_too(client, db_session, account_id, usd_rate):
    _post(client, account_id, _row("-100.00", "2.50", currency="USD"))
    assert _balance(client, account_id) == -82


def test_rates_are_read_before_any_pending_write(client, db_session, fresh_db, account_id, monkeypatch):
    async def rate(day, currency):
        with fresh_db() as other:
            other.execute(text("PRAGMA busy_timeout = 100"))
            other.execute(text("UPDATE accounts SET name = name"))
            other.commit()
        return {"USD": 1.25, "GBP": 0.8}[currency]

    async def series(start, end, currency):
        await rate(start, currency)
        return {}

    monkeypatch.setattr(exchange_rates, "fetch_historical_rate", rate)
    monkeypatch.setattr(exchange_rates, "fetch_rate_series", series)
    body = _post(client, account_id, _row("-50.00", currency="USD"), _row("-8.00", currency="GBP"))
    assert body["imported"] == 2
    assert _balance(client, account_id) == -50
