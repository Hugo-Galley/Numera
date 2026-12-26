"""Génération des opérations récurrentes (tâche de fond horaire, déclenchement manuel).

Les récurrences gérées par la configuration salaire sont exclues : `services/salary_generation.py`
s'en charge seul (une double génération créait des centaines de salaires en double).
"""
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.core.time import now_local
from app.domain.finance import get_recurring_occurrences, month_label_from_date
from app.domain.recurring import generation_start, transfer_credit_date
from app.integrations.currency import CurrencyConversionError
from app.models.account import Account
from app.models.investment_transaction import InvestmentTransaction
from app.models.recurring_transaction import RecurringTransaction
from app.models.transaction import Transaction
from app.repositories.budget import recurring as repo
from app.services.budget.balances import recalculate_running_balances
from app.services.budget.recurring_plan import PlannedOccurrence, SecurityLeg, plan_occurrence, transfer_credit
from app.services.budget.tracked import tracked_rules
from app.services.budget.transfers import auto_link_transfers, create_counterpart
from app.services.investissement.holdings.rebuild import rebuild_holdings

logger = get_logger(__name__)


async def _commit_unit(db: Session, unit: "_Generation") -> None:
    """Un seul commit, après positions et soldes des comptes touchés : jamais d'écriture validée avec un solde faux."""
    db.flush()  # autoflush désactivé : les lignes générées doivent être en base avant positions et soldes
    for acc_id in unit.holding_accounts:
        await rebuild_holdings(db, acc_id)
    for acc_id in unit.accounts:
        recalculate_running_balances(db, acc_id)
    db.commit()


async def _credit_transfer(db: Session, sortie: Transaction, rd: RecurringTransaction, account: Account, dest: Account,
                           when: datetime) -> bool:
    """Crée la contrepartie d'une sortie en transit. False sans taux, ou si une autre génération s'en est chargée."""
    amount = sortie.amount
    try:
        transfer_amount, trade = await transfer_credit(db, rd, account, dest, amount, rd.currency, when)
    except CurrencyConversionError as exc:
        logger.warning(f"Deferring credit of recurring transfer {rd.id} ({when.date()}): {exc}")
        return False
    still_due = repo.lock_transfer_due(db, sortie.id)
    if still_due:
        db.refresh(sortie)
    if not still_due or sortie.amount != amount:
        db.commit()  # rend le verrou
        return False
    await create_counterpart(
        db, sortie, dest, date=when, amount=transfer_amount,
        origin="recurring", recurring_transaction_id=rd.id, trade=trade,
    )
    sortie.transfer_credit_due = None
    await _commit_unit(db, _Generation(accounts={dest.id}, holding_accounts={dest.id} if trade else set()))
    return True


async def credit_pending_transfers(db: Session, now: datetime) -> int:
    """Crédite les virements récurrents à arrivée différée dont la date d'arrivée est passée.

    Une sortie d'une telle règle reste « en transit » (`transfer_credit_due`) jusqu'à son jour d'arrivée.
    Si elle a été liée entre-temps (contrepartie importée puis rapprochée) ou que sa règle n'a plus de
    destination, l'échéance est simplement levée : jamais deux crédits pour une sortie.
    """
    due = repo.transfers_due(db, now)
    # Règles et comptes du lot chargés en deux requêtes (jamais trois lectures par sortie)
    rules = repo.rules_by_ids(db, {s.recurring_transaction_id for s in due if s.recurring_transaction_id})
    accounts = repo.accounts_by_ids(
        db, {s.account_id for s in due} | {rd.transfer_to_account_id for rd in rules.values() if rd.transfer_to_account_id})
    to_credit = []
    for sortie in due:
        when = sortie.transfer_credit_due
        rd = rules.get(sortie.recurring_transaction_id) if sortie.recurring_transaction_id else None
        dest = accounts.get(rd.transfer_to_account_id) if rd and rd.transfer_to_account_id else None
        account = accounts.get(sortie.account_id)
        already_linked = sortie.is_transfer or sortie.linked_transaction_id or sortie.linked_investment_transaction_id
        if not dest or not account or rd is None or when is None or already_linked or sortie.is_transfer_ignored:
            sortie.transfer_credit_due = None
        else:
            to_credit.append((sortie, rd, account, dest, when))
    if len(to_credit) < len(due):
        db.commit()  # échéances levées, en une écriture groupée, avant tout appel réseau
    credited = 0
    for item in to_credit:
        sortie_id = item[0].id
        try:
            credited += await _credit_transfer(db, *item)
        except Exception:
            db.rollback()
            logger.exception("Credit of transfer %s: rolled back", sortie_id)
    return credited


@dataclass
class _Generation:
    """Compteurs et comptes à recalculer d'un passage de génération."""
    generated: int = 0
    accounts: set[int] = field(default_factory=set)
    holding_accounts: set[int] = field(default_factory=set)


def _write_security_occurrence(db: Session, rd: RecurringTransaction, plan: PlannedOccurrence, leg: SecurityLeg, run: _Generation) -> None:
    tx_amount, tx_original = plan.amount, rd.amount
    if leg.invested is not None:
        # Parts entières : le montant suit le coût des parts (original_amount au prorata)
        tx_original = round(rd.amount * leg.invested / plan.amount, 2) if plan.amount else leg.invested
        tx_amount = leg.invested
    db.add(InvestmentTransaction(
        account_id=rd.account_id,
        date=plan.when,
        type=leg.type,
        amount=tx_amount,
        currency=rd.currency,
        original_amount=tx_original,
        note=rd.note or rd.name,
        asset_class=rd.asset_class,
        sector=rd.sector,
        geographic_zone=rd.geographic_zone,
        ticker=rd.ticker.upper().strip() if rd.ticker else None,
        isin=rd.isin.upper().strip() if rd.isin else None,
        quantity=leg.quantity,
        unit_price=leg.unit_price,
        price_currency=leg.price_currency,
        etf_profile_id=rd.etf_profile_id,
        recurring_transaction_id=rd.id,
    ))
    if rd.ticker:
        run.holding_accounts.add(rd.account_id)


async def _write_cash_occurrence(db: Session, rd: RecurringTransaction, plan: PlannedOccurrence, run: _Generation) -> None:
    """Échéance en espèces, et sa contrepartie de virement."""
    dest = repo.get_account(db, rd.transfer_to_account_id) if rd.transfer_to_account_id else None
    new_tx = Transaction(
        account_id=rd.account_id,
        date=plan.when,
        month_label=month_label_from_date(plan.when),
        type=rd.type,
        merchant=rd.name,
        category_id=rd.category_id,
        amount=plan.amount,
        currency=rd.currency,
        original_amount=rd.amount,
        running_balance=0.0,
        note=rd.note or rd.name,
        is_recurring=True,
        recurring_transaction_id=rd.id,
        transfer_credit_due=transfer_credit_date(plan.when, rd.transfer_credit_day) if dest and rd.transfer_credit_day else None,
    )
    db.add(new_tx)
    # Crédit différé : la contrepartie est créée par credit_pending_transfers au jour d'arrivée
    if plan.credit is not None and dest is not None:
        transfer_amount, trade = plan.credit
        db.flush()
        await create_counterpart(
            db, new_tx, dest, date=plan.when, amount=transfer_amount,
            origin="recurring", recurring_transaction_id=rd.id, trade=trade,
        )
        run.accounts.add(dest.id)
        if trade:
            run.holding_accounts.add(dest.id)


async def _generate_rule(db: Session, rd: RecurringTransaction, now: datetime, run: _Generation) -> None:
    """Prépare les échéances dues (réseau), puis prend le verrou et les écrit. L'appelant valide et rend le verrou."""
    start_search = generation_start(rd.start_date, rd.last_generated_date)
    if start_search >= now:
        return
    occurrences = get_recurring_occurrences(rd, start_search, now)
    account = repo.get_account(db, rd.account_id)
    if not account:
        logger.warning(f"Account {rd.account_id} not found for recurring tx {rd.id}. Disabling rule to prevent infinite retries.")
        rd.is_active = False
        if occurrences:
            rd.last_generated_date = occurrences[-1]
        return
    read = repo.rule_values(rd)
    plans: list[PlannedOccurrence] = []
    for occ in occurrences:
        plan = await plan_occurrence(db, rd, account, occ)
        if plan is None:
            break  # pas de taux : last_generated_date reste avant cette échéance, réessayée plus tard
        plans.append(plan)
    if not plans:
        return

    # Tâche de fond et saisie en même temps : la seconde génération attend ici, puis relit ce que la première a validé
    if not repo.lock_rule(db, rd.id):
        return
    db.refresh(rd)
    if repo.rule_values(rd) != read:
        logger.info(f"Recurring tx {rd.id} changed during its generation, left to the next pass")
        return
    for plan in plans:
        if plan.security is not None:
            _write_security_occurrence(db, rd, plan, plan.security, run)
        else:
            await _write_cash_occurrence(db, rd, plan, run)
        run.generated += 1
        run.accounts.add(rd.account_id)
        rd.last_generated_date = plan.when


async def generate_recurring_transactions(db: Session) -> int:
    """Génère les opérations dues de toutes les récurrences actives ; renvoie le nombre créé.

    Une règle (ou un crédit différé) est une unité de travail : positions et soldes recalculés, puis un commit.
    Une erreur annule cette unité seule, les autres règles sont générées. Deux générations simultanées ne créent
    qu'une opération par échéance (`repo.lock_rule`)."""
    now = now_local()
    run = _Generation()
    tracked = {rule.id for rule in tracked_rules(db)}  # compte relié à une banque : l'opération reçue fait foi
    for rule_id, rd in [(rule.id, rule) for rule in repo.generatable_rules(db) if rule.id not in tracked]:
        unit = _Generation()
        try:
            await _generate_rule(db, rd, now, unit)
            await _commit_unit(db, unit)
        except Exception:
            db.rollback()
            logger.exception("Recurring rule %s: generation rolled back", rule_id)
            continue
        run.generated += unit.generated
        run.accounts |= unit.accounts

    run.generated += await credit_pending_transfers(db, now)

    if run.generated > 0:
        await auto_link_transfers(db)
        logger.info(f"Generated {run.generated} recurring transactions")
    return run.generated


def skip_past_occurrences(db: Session, account_id: int) -> None:
    """Compte délié de sa banque : la génération reprend aux prochaines échéances, sans rattraper les passées."""
    now = now_local()
    for rule in repo.auto_generated_rules(db, account_id):
        rule.last_generated_date = max(rule.last_generated_date or now, now)
