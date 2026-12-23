"""Créances en plusieurs devises (un total par devise, jamais d'addition au pair) et coût de la recherche d'entrées."""
from datetime import datetime, timedelta

from app.models.account import Account
from app.models.transaction import Transaction
from app.services.budget import reimbursements as remb


def _account(db, name, currency="EUR"):
    account = Account(name=name, type="courant", currency=currency, active=True)
    db.add(account)
    db.commit()
    return account


def _tx(account, type_, amount, day, merchant="X"):
    return Transaction(account_id=account.id, date=day, month_label="Novembre", type=type_, merchant=merchant,
                       amount=amount, original_amount=amount, currency=account.currency, running_balance=0.0)


def _claim(db, account, debtor, amount):
    sortie = _tx(account, "Sortie", amount, datetime(2026, 11, 3))
    db.add(sortie)
    db.commit()
    return remb.create_claim(db, sortie.id, debtor, amount)


def test_summary_gives_one_total_per_currency(client, db_session):
    eur, usd = _account(db_session, "A"), _account(db_session, "B", "USD")
    _claim(db_session, eur, "Paul", 100.0)
    _claim(db_session, usd, "paul ", 108.0)
    _claim(db_session, eur, "Zoé", 150.0)

    assert client.get("/reimbursements/summary").json() == {
        "total_due": [{"currency": "EUR", "amount": 250.0}, {"currency": "USD", "amount": 108.0}],
        "debtors": [
            {"debtor": "Zoé", "claims": 1, "due": [{"currency": "EUR", "amount": 150.0}]},
            {"debtor": "Paul", "claims": 2, "due": [{"currency": "EUR", "amount": 100.0}, {"currency": "USD", "amount": 108.0}]},
        ],
    }


def test_summary_without_open_claim_is_empty(client):
    assert client.get("/reimbursements/summary").json() == {"total_due": [], "debtors": []}


def test_candidates_read_allocations_in_one_query(client, db_session, measure_queries):
    """1 000 entrées proposables : le nombre de requêtes ne suit pas le nombre d'entrées."""
    account = _account(db_session, "A")
    claim = _claim(db_session, account, "Paul", 50.0)
    other = _claim(db_session, account, "Luc", 30.0)
    day = datetime(2026, 11, 4)
    entrees = [_tx(account, "Entree", 40.0, day + timedelta(minutes=i)) for i in range(1000)]
    db_session.add_all(entrees)
    db_session.commit()
    first = entrees[0].id
    remb.allocate(db_session, other, first, 25.0)
    claim_id = claim.id
    db_session.expire_all()

    resp, count = measure_queries(lambda: client.get(f"/reimbursements/claims/{claim_id}/candidates"))

    assert resp.status_code == 200
    assert len(resp.json()) == remb.CANDIDATE_LIMIT
    assert next(c["available"] for c in resp.json() if c["id"] == first) == 15.0  # 40 − 25 déjà affectés ailleurs
    assert count <= 30
