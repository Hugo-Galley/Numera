"""Libellés produits par le serveur dans le Sankey, le money-flow et les dépenses par catégorie : langue de l'interface."""
from types import SimpleNamespace

import pytest

from app.core.i18n import set_language
from app.domain.reports import sankey_graph
from app.domain.set_aside import SetAside
from tests.clock import FROZEN_NOW


@pytest.fixture(autouse=True)
def _reset_language():
    set_language("fr")
    yield
    set_language("fr")


def _names(graph):
    return [n["name"] for n in graph["nodes"]]


def _graph(total_income, invest, spent, extra_income=0.0):
    cat = SimpleNamespace(id=1, name="Courses", color="#000", category_group=None)
    expenses = {1: {"obj": cat, "total": spent}}
    return sankey_graph([{"name": "Salaire", "total": total_income, "color": "#0f0"}], total_income + extra_income,
                        SetAside(savings=200, invested=invest), expenses)


def test_sankey_fixed_nodes_in_french_by_default():
    assert {"Budget", "Investissements", "Mis de côté", "Reste sur le compte"} <= set(_names(_graph(3000, 500, 1000)))
    assert "Déficit / Trésorerie" in _names(_graph(1000, 0, 1500))


def test_sankey_fixed_nodes_follow_language():
    set_language("en")
    names = _names(_graph(3000, 500, 1000))
    assert {"Budget", "Investments", "Set aside", "Left in the account"} <= set(names)
    assert "Deficit / Cash" in _names(_graph(1000, 0, 1500))
    assert "Courses" in names
    assert "Salaire" in names
    set_language("es")
    assert {"Presupuesto", "Inversiones", "Apartado", "Queda en la cuenta"} <= set(_names(_graph(3000, 500, 1000)))


def test_sankey_adjustment_label_follows_language():
    from app.core.i18n import tr
    assert tr("reports.sankey.adjustment") == "Reliquat / Ajustement"
    set_language("en")
    assert tr("reports.sankey.adjustment") == "Remainder / Adjustment"


def test_sankey_route_other_income_and_dividends_follow_language(client, db_session, frozen_clock):
    from app.models.account import Account
    from app.models.investment_transaction import InvestmentTransaction
    from app.models.transaction import Transaction

    now = FROZEN_NOW
    acc = Account(name="Courant", type="courant", currency="EUR")
    inv = Account(name="PEA", type="investissement", currency="EUR")
    db_session.add_all([acc, inv])
    db_session.flush()
    db_session.add(Transaction(account_id=acc.id, date=now.replace(day=1, hour=1), amount=1200, original_amount=1200, running_balance=1200,
                               merchant="Employeur", month_label="m",
                               type="Entree"))
    db_session.add(InvestmentTransaction(account_id=inv.id, date=now.replace(day=1, hour=1), amount=50, original_amount=50,
                                         type="dividende"))
    db_session.commit()
    params = {"month": now.month, "year": now.year}
    fr = [n["name"] for n in client.get("/analytics/sankey", params=params).json()["nodes"]]
    en = [n["name"] for n in client.get("/analytics/sankey", params=params, headers={"Accept-Language": "en"})
          .json()["nodes"]]
    assert "Autres Revenus" in fr
    assert "Dividendes" in fr
    assert "Other income" in en
    assert "Dividends" in en
    assert "Autres Revenus" not in en


def test_expenses_by_category_uncategorized_follows_language(client, db_session, frozen_clock):
    from app.models.account import Account
    from app.models.transaction import Transaction

    now = FROZEN_NOW
    acc = Account(name="Courant", type="courant", currency="EUR")
    db_session.add(acc)
    db_session.flush()
    db_session.add(Transaction(account_id=acc.id, date=now.replace(day=1, hour=1), amount=40, original_amount=40, running_balance=-40,
                               merchant="Boutique", month_label="m",
                               type="Sortie"))
    db_session.commit()
    params = {"month": now.month, "year": now.year}
    fr = client.get("/analytics/expenses-by-category", params=params).json()
    en = client.get("/analytics/expenses-by-category", params=params, headers={"Accept-Language": "en"}).json()
    assert "Sans catégorie" in str(fr)
    assert "Uncategorized" in str(en)
    assert "Sans catégorie" not in str(en)
