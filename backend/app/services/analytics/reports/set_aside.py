"""Mis de côté et investi du mois : source unique du Sankey et du money-flow.

Un virement lié se classe d'après le type du compte de destination, une sortie non liée d'après le rôle de sa catégorie.
Vue globale : `savings + invested` = `mis_de_cote` du budget."""
from datetime import datetime

from sqlalchemy.orm import Session

from app.domain.currency import FlowRates
from app.domain.set_aside import SetAside
from app.models.account import Account
from app.repositories.analytics import budget as repo


def compute_set_aside(db: Session, start: datetime, end: datetime, account: Account | None, fx: FlowRates,
                      tr_accounts: set[int]) -> SetAside:
    if account is None:
        return _global(db, start, end, fx, tr_accounts)
    aside = SetAside(
        savings=repo.account_transactions_sum(db, account.id, start, end, ["Sortie"], roles=("epargne",)),
        invested=repo.account_transactions_sum(db, account.id, start, end, ["Sortie"], roles=("investissement",)))
    if account.type == "courant":
        for row in repo.account_transfers(db, account.id, start, end):
            aside.add_transfer(row.account_type, row.name, row.total if row.type == "Sortie" else -row.total)
    return aside


def _global(db: Session, start: datetime, end: datetime, fx: FlowRates, tr_accounts: set[int]) -> SetAside:
    aside = SetAside(
        savings=fx.total(repo.categorized_investments_by_currency(db, start, end, tr_accounts, ("epargne",))),
        invested=fx.total(repo.categorized_investments_by_currency(db, start, end, tr_accounts, ("investissement",))))
    for row in repo.budget_versements_by_account(db, start, end):
        aside.add_transfer("investissement", row.name, fx.convert(row.total, row.currency, row.day))
    for row in repo.savings_transfers(db, start, end):
        amount = fx.convert(row.total, row.currency, row.day)
        aside.add_transfer(row.account_type, row.name, amount if row.type == "Entree" else -amount)
    return aside
