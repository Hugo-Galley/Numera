"""Nombre de requêtes SQL des routes lourdes : il ne doit pas croître avec le volume (N+1, skill numera-performance).

Chaque route est mesurée sur un petit jeu (3 comptes), puis sur un jeu cinq fois plus gros (15 comptes, plus de
1 500 transactions, avec catégories, marchands, tags et virements appariés). L'écart toléré couvre les lectures
qui dépendent légitimement du nombre de comptes par lot (pas par ligne)."""
from datetime import timedelta
from itertools import pairwise

import pytest

from app.models.account import Account
from app.models.category import Category
from app.models.merchant import Merchant
from app.models.tag import Tag
from app.models.transaction import Transaction
from tests.clock import FROZEN_NOW

pytestmark = pytest.mark.usefixtures("frozen_clock")

TYPES = ("courant", "epargne", "investissement")
DAYS = 110  # un peu plus de 3 mois, pour kpi-history


def _add_accounts(db, start: int, count: int) -> None:
    """`count` comptes, chacun avec sa catégorie, son marchand, son tag et ~DAYS transactions."""
    accounts = [Account(name=f"Compte {i}", type=TYPES[i % 3], currency="EUR", active=True) for i in range(start, start + count)]
    categories = [Category(name=f"Catégorie {i}", type="depense", monthly_limit=500.0) for i in range(start, start + count)]
    merchants = [Merchant(name=f"Marchand {i}") for i in range(start, start + count)]
    tags = [Tag(name=f"Tag {i}", color="#000000") for i in range(start, start + count)]
    db.add_all([*accounts, *categories, *merchants, *tags])
    db.flush()
    rows = []
    for acc, cat, merchant, tag in zip(accounts, categories, merchants, tags, strict=True):
        balance = 0.0
        for d in range(DAYS, 0, -1):
            when = FROZEN_NOW - timedelta(days=d)
            kind, amount = ("Entree", 100.0) if d % 7 == 0 else ("Sortie", 12.5)
            balance += amount if kind == "Entree" else -amount
            tx = Transaction(account_id=acc.id, date=when, month_label=when.strftime("%Y-%m"), type=kind,
                             merchant=merchant.name, merchant_id=merchant.id, amount=amount, original_amount=amount,
                             currency="EUR", running_balance=balance, category_id=cat.id)
            tx.tags = [tag]
            rows.append(tx)
    # Virements appariés entre comptes consécutifs
    pairs = []
    for a, b in pairwise(accounts):
        when = FROZEN_NOW - timedelta(days=3)
        pairs.append(tuple(
            Transaction(account_id=acc.id, date=when, month_label=when.strftime("%Y-%m"), type=kind, merchant="Virement",
                        amount=50.0, original_amount=50.0, currency="EUR", running_balance=0.0, is_transfer=True)
            for acc, kind in ((a, "Sortie"), (b, "Entree"))))
    db.add_all([*rows, *(tx for pair in pairs for tx in pair)])
    db.flush()
    for out, inc in pairs:
        out.linked_transaction_id, inc.linked_transaction_id = inc.id, out.id
    db.commit()


# N+1 connus, signalés et non corrigés ici (session architecture). `strict=True` : le jour où la route ne croît
# plus, le test passe et la suite échoue tant que le marqueur n'est pas retiré.
N_PLUS_ONE_ALIASES = pytest.mark.xfail(strict=True, reason=(
    "N+1 : merchant_aliases relu une fois par marchand de la page (Merchant.aliases en chargement paresseux)"))
N_PLUS_ONE_VALUATION = pytest.mark.xfail(strict=True, reason=(
    "N+1 : holding_baseline_items et investment_transactions relus une fois par compte d'investissement "
    "(valorisation des comptes, services/comptes/wealth.py)"))

ROUTES = [
    pytest.param("/transactions", {"limit": 200}, marks=N_PLUS_ONE_ALIASES, id="transactions"),
    pytest.param("/accounts", {}, marks=N_PLUS_ONE_VALUATION, id="accounts"),
    pytest.param("/analytics/budget", {"month": 11, "year": 2026}, marks=N_PLUS_ONE_VALUATION, id="budget"),
    pytest.param("/analytics/kpi-history", {"months_count": 6}, id="kpi-history"),
    pytest.param("/analytics/money-flow", {"month": 11, "year": 2026}, marks=N_PLUS_ONE_VALUATION, id="money-flow"),
    pytest.param("/analytics/sankey", {"month": 11, "year": 2026}, marks=N_PLUS_ONE_VALUATION, id="sankey"),
]


@pytest.mark.parametrize(("path", "params"), ROUTES)
def test_queries_do_not_grow_with_volume(client, db_session, measure_queries, path, params):
    _add_accounts(db_session, 0, 3)
    response, few = measure_queries(lambda: client.get(path, params=params))
    assert response.status_code == 200, response.text
    _add_accounts(db_session, 3, 12)  # 15 comptes, plus de 1 600 transactions
    assert db_session.query(Transaction).count() > 1500

    response, many = measure_queries(lambda: client.get(path, params=params))

    assert response.status_code == 200, response.text
    assert many - few <= 3, f"{path} : {few} requêtes à 3 comptes, {many} à 15 (N+1 ?)"
