"""Sankey et money-flow : « Mis de côté », « Investissements » et « Reste sur le compte » viennent des mêmes montants."""
from datetime import datetime

import pytest

from app.models.account import Account
from app.models.category import Category
from app.models.exchange_rate import HistoricalExchangeRate
from app.models.investment_transaction import InvestmentTransaction
from app.models.transaction import Transaction
from tests.api_data import budget, get, sankey_sides

pytestmark = pytest.mark.usefixtures("frozen_clock")

DAY = datetime(2026, 10, 6)
OCTOBER = {"month": 10, "year": 2026}


class Bank:
    """Saisit des opérations et leurs virements liés, comme la banque et les règles de virement les laissent en base."""

    def __init__(self, db):
        self.db = db
        self.roles = {role: Category(name=f"Catégorie {role}", type="depense", role=role) for role in ("epargne", "investissement")}
        db.add_all(self.roles.values())
        db.commit()

    def account(self, name, type_="courant", currency="EUR", **extra):
        account = Account(name=name, type=type_, currency=currency, active=True, **extra)
        self.db.add(account)
        self.db.commit()
        return account

    def tx(self, account, type_, amount, merchant="X", role=None, **extra):
        tx = Transaction(account_id=account.id, date=DAY, month_label="x", type=type_, merchant=merchant, amount=amount,
                         original_amount=amount, currency=account.currency, running_balance=0.0,
                         category_id=self.roles[role].id if role else None, **extra)
        self.db.add(tx)
        self.db.commit()
        return tx

    def transfer(self, source, target, amount, received=None):
        out = self.tx(source, "Sortie", amount, f"VIR {target.name}", is_transfer=True)
        inc = self.tx(target, "Entree", received or amount, f"VIR {source.name}", is_transfer=True, linked_transaction_id=out.id)
        out.linked_transaction_id = inc.id
        self.db.commit()

    def deposit(self, source, target, amount):
        """Versement sur un compte titres, relié à la sortie du compte qui l'alimente."""
        operation = InvestmentTransaction(account_id=target.id, date=DAY, type="versement", amount=amount, original_amount=amount,
                                          currency=target.currency)
        self.db.add(operation)
        self.db.commit()
        self.tx(source, "Sortie", amount, f"VIR {target.name}", is_transfer=True, linked_investment_transaction_id=operation.id)


@pytest.fixture
def bank(db_session):
    return Bank(db_session)


def _sides(client, **view):
    """(entrées, sorties) du nœud Budget, après avoir vérifié son équilibre et l'accord avec le money-flow."""
    incoming, outgoing = sankey_sides(client, 10, **view)
    assert sum(incoming.values()) == pytest.approx(sum(outgoing.values()))
    flow = get(client, "/analytics/money-flow", **OCTOBER, **view)

    def net(out, back):
        return pytest.approx(outgoing.get(out, 0) - incoming.get(back, 0))

    assert flow["savings"]["amount"] == net("Mis de côté", "Repris sur l'épargne")
    assert flow["investments"]["amount"] == net("Investissements", "Retiré des placements")
    drawn = incoming.get("Déficit / Trésorerie", 0) + incoming.get("Déjà sur le compte", 0)
    assert flow["remainder"]["amount"] == pytest.approx(outgoing.get("Reste sur le compte", 0) - drawn)
    assert flow["other_accounts"]["amount"] == net("Autres comptes", "Autres comptes")
    if not view:  # même argent que « Mis de côté » du budget, seulement ventilé
        assert flow["savings"]["amount"] + flow["investments"]["amount"] == pytest.approx(budget(client, 10)["mis_de_cote"], abs=0.01)
    return incoming, outgoing


def test_each_movement_lands_once_in_the_right_node(client, bank):
    main, livret = bank.account("Courant"), bank.account("Livret A", "epargne")
    insurance, pea = bank.account("Spirica", "assurance_vie"), bank.account("PEA", "investissement")
    bank.tx(main, "Entree", 1609.04, "PAIE")
    bank.tx(main, "Sortie", 585.58, "COURSES")
    bank.tx(main, "Sortie", 20.60, "COURTIER", role="investissement")
    bank.deposit(main, pea, 500)
    bank.transfer(main, insurance, 100)
    bank.transfer(main, livret, 130)
    bank.tx(main, "Sortie", 20, "CAGNOTTE", role="epargne")

    incoming, outgoing = _sides(client)

    assert incoming == {"Autres Revenus": 1609.04}
    assert outgoing == {"Sans catégorie": 585.58, "Investissements": 620.60, "Mis de côté": 150, "Reste sur le compte": 252.86}
    figures = budget(client, 10)
    assert (figures["investissements_du_mois"], figures["mis_de_cote"]) == (540.60, 770.60)  # définitions du budget inchangées
    flow = get(client, "/analytics/money-flow", **OCTOBER)
    assert [(i["name"], i["amount"]) for i in flow["top_savings"]] == [("Livret A", 130), ("CAGNOTTE", 20)]
    assert [(i["name"], i["amount"]) for i in flow["top_investments"]] == [("PEA", 500), ("Spirica", 100), ("COURTIER", 20.6)]


def test_money_taken_back_enters_the_budget(client, bank):
    main, livret, insurance = bank.account("Courant"), bank.account("Livret A", "epargne"), bank.account("AV", "assurance_vie")
    bank.tx(main, "Entree", 1000, "PAIE")
    bank.tx(main, "Sortie", 1300, "TRAVAUX")
    bank.transfer(main, livret, 100)
    bank.transfer(livret, main, 350)
    bank.transfer(insurance, main, 40)

    incoming, outgoing = _sides(client)

    assert incoming == {"Autres Revenus": 1000, "Repris sur l'épargne": 250, "Retiré des placements": 40, "Déficit / Trésorerie": 10}
    assert outgoing == {"Sans catégorie": 1300}


def test_month_without_income_draws_on_the_account(client, bank):
    main, livret = bank.account("Courant"), bank.account("Livret A", "epargne")
    bank.tx(main, "Sortie", 80, "COURSES")
    bank.transfer(main, livret, 50)

    assert _sides(client) == ({"Déficit / Trésorerie": 80, "Déjà sur le compte": 50}, {"Sans catégorie": 80, "Mis de côté": 50})


def test_foreign_savings_account_is_converted_at_the_rate_of_the_day(client, bank, db_session):
    db_session.add(HistoricalExchangeRate(date=DAY.date(), currency="USD", rate=2.0))
    main, dollars = bank.account("Courant"), bank.account("Savings", "epargne", "USD")
    bank.tx(main, "Entree", 1000, "PAIE")
    bank.transfer(main, dollars, 100, received=200)

    assert _sides(client)[1] == {"Mis de côté": 100, "Reste sur le compte": 900}
    assert _sides(client, account_id=main.id)[1] == {"Mis de côté": 100, "Reste sur le compte": 900}


def test_third_party_accounts_stay_out_of_the_global_view(client, bank):
    main, child = bank.account("Courant"), bank.account("Livret de Léa", "epargne", held_for="Léa")
    bank.tx(main, "Entree", 1000, "PAIE")
    bank.transfer(main, child, 60)
    bank.tx(child, "Sortie", 5, "JOUET", role="epargne")

    assert _sides(client) == ({"Autres Revenus": 1000}, {"Reste sur le compte": 1000})


def test_current_account_view_shows_where_its_transfers_went(client, bank):
    main, second = bank.account("Courant"), bank.account("Compte joint")
    livret, child = bank.account("Livret A", "epargne"), bank.account("Livret de Léa", "epargne", held_for="Léa")
    insurance, pea = bank.account("AV", "assurance_vie"), bank.account("PEA", "investissement")
    bank.tx(main, "Solde Initial", 5000, "Solde Initial")
    bank.tx(main, "Entree", 2000, "PAIE")
    bank.tx(main, "Interets", 3, "INTERETS")
    bank.tx(main, "Sortie", 700, "LOYER")
    bank.tx(main, "Sortie", 25, "CAGNOTTE", role="epargne")
    bank.transfer(main, livret, 200)
    bank.transfer(livret, main, 50)
    bank.transfer(main, insurance, 100)
    bank.deposit(main, pea, 300)
    bank.transfer(main, second, 80)
    bank.transfer(main, child, 15)
    bank.tx(main, "Sortie", 10, "VIR INCONNU", is_transfer=True)
    bank.transfer(second, main, 30)

    incoming, outgoing = _sides(client, account_id=main.id)

    assert sum(incoming.values()) == 2003
    assert outgoing == {"Sans catégorie": 700, "Mis de côté": 175, "Investissements": 400, "Autres comptes": 75, "Reste sur le compte": 653}
    # Reste = variation du solde du compte, Solde Initial exclu
    assert 653 == 2000 + 3 - 700 - 25 - 200 + 50 - 100 - 300 - 80 - 15 - 10 + 30


def test_current_account_fed_by_another_one(client, bank):
    main, second = bank.account("Courant"), bank.account("Compte joint")
    bank.transfer(main, second, 500)
    bank.tx(second, "Sortie", 420, "COURSES")
    # Découvert de départ d'un compte relié à une banque : un solde initial, pas un virement vers un autre compte
    bank.tx(second, "Sortie", 90, "Solde Initial", is_transfer=True, original_merchant="Solde Initial")

    assert _sides(client, account_id=second.id) == ({"Autres comptes": 500}, {"Sans catégorie": 420, "Reste sur le compte": 80})


def test_savings_and_securities_account_views_do_not_change(client, bank):
    main, livret, pea = bank.account("Courant"), bank.account("Livret A", "epargne"), bank.account("PEA", "investissement")
    bank.transfer(main, livret, 200)
    bank.tx(livret, "Interets", 12, "INTERETS")
    bank.tx(livret, "Sortie", 2, "COURTIER", role="investissement")
    bank.deposit(main, pea, 300)

    assert sankey_sides(client, 10, account_id=livret.id) == ({"Autres Revenus": 12}, {"Investissements": 2, "Épargne": 10})
    assert sankey_sides(client, 10, account_id=pea.id) == ({"Versements": 300}, {"Épargne": 300})
