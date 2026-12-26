"""Récurrences d'un compte relié à une banque : jamais générées, reconnues dans les opérations reçues.

Rien d'attendu n'est stocké : une échéance est en attente tant qu'aucune opération ne lui est rattachée. Seules les
réponses de l'utilisateur sont en base (`recurring_decisions`). Règles de reconnaissance : `domain/expected.py`.
La contrepartie d'un virement passe par le crédit différé des récurrences (`transfer_credit_due`)."""
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleError, NotFoundError
from app.core.i18n import tr
from app.core.logging import get_logger
from app.core.time import end_of_today, now_local, utcnow_naive
from app.domain import expected as calc
from app.domain.finance import get_recurring_occurrences
from app.domain.recurring import generation_start, transfer_credit_date
from app.domain.salary import month_key, salary_amount
from app.domain.subscription_detection import PRICE_STEP
from app.models.recurring_decision import RecurringDecision
from app.models.recurring_transaction import RecurringTransaction
from app.models.salary_month import SalaryMonth
from app.models.transaction import Transaction
from app.repositories.analytics import audit as audit_repo
from app.repositories.analytics import reports as report_repo
from app.repositories.budget import expected as repo
from app.repositories.budget import salary as salary_repo
from app.repositories.budget import transactions as tx_repo
from app.repositories.comptes import banking as bank_repo
from app.schemas.expected_recurring import ExpectedAnswer, ExpectedOperation, ExpectedRecurringRead, MissingRecurring
from app.services.budget.recurring import credit_pending_transfers
from app.services.budget.tracked import tracked_rules
from app.services.budget.transfers import link_pair

logger = get_logger(__name__)

CONFIRMED_LOOKBACK = timedelta(days=400)  # un import peut apporter un an de relevés
LOOKBACK = timedelta(days=45)  # échéance plus ancienne : oubliée
RECOGNIZED_DAYS = 30
BEFORE, AFTER = timedelta(days=calc.DAYS_BEFORE), timedelta(days=calc.DAYS_AFTER)


@dataclass(frozen=True)
class Pending:
    """Échéance attendue ; `month` : mois de paie d'un salaire."""
    rule: RecurringTransaction
    due: datetime
    amount: float
    salary: bool = False
    month: SalaryMonth | None = None
    tolerance: float = calc.TOLERANCE

    def expectation(self) -> calc.Expected:
        return calc.Expected(self.rule.id, self.rule.name, self.rule.type, self.due.date(), self.amount,
                             calc.SALARY_TOLERANCE if self.salary else self.tolerance, strict=self.salary)


def _day(moment: datetime) -> datetime:
    return datetime.combine(moment.date(), time.min)


class _Salaries:
    """Date et montant de paie attendus, lus une fois pour toutes les échéances."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.configs = repo.salary_configs(db)
        self.months = repo.salary_months(db, [c.id for c in self.configs.values()]) if self.configs else {}

    def span(self, rule: RecurringTransaction, start: datetime, end: datetime) -> tuple[datetime, datetime]:
        """Échéances à examiner : la date de paie du mois peut tomber loin du jour habituel de la récurrence."""
        return (start.replace(day=1), end + timedelta(days=31)) if rule.id in self.configs else (start, end)

    def pending(self, rule: RecurringTransaction, due: datetime) -> Pending:
        config = self.configs.get(rule.id)
        if config is None:
            return Pending(rule, due, rule.amount)
        label = month_key(due.year, due.month)
        month = self.months.get((config.id, label))
        days = salary_repo.count_telecommuting_days(self.db, config.id, label)
        amount = salary_amount(config.net_salary, days, config.ticket_employee_share)
        when = datetime.combine(month.salary_date, time.min) if month else due
        return Pending(rule, when, amount, salary=True, month=month)


def pending(db: Session, now: datetime, until: datetime | None = None) -> list[Pending]:
    """Échéances sans opération rattachée, de la liaison du compte (45 jours au plus) à `until`."""
    linked = bank_repo.linked_since(db)
    rules = repo.tracked_rules(db, linked) if linked else []
    if not rules:
        return []
    floor = _day(now - LOOKBACK)
    done: dict[int, list[date]] = defaultdict(list)
    for tx in repo.realized(db, [r.id for r in rules], floor - BEFORE):
        if tx.recurring_transaction_id is not None:
            done[tx.recurring_transaction_id].append(tx.date.date())
    salaries = _Salaries(db)
    end = until or now + BEFORE + timedelta(days=1)
    result: list[Pending] = []
    for rule in rules:
        start = max(generation_start(rule.start_date, rule.last_generated_date), _day(linked[rule.account_id]), floor)
        for occurrence in get_recurring_occurrences(rule, *salaries.span(rule, start, end)):
            item = salaries.pending(rule, occurrence)
            if not start <= item.due < end:
                continue
            match = next((d for d in done[rule.id] if calc.in_window(d, item.due.date())), None)
            if match is None:
                result.append(item)
            else:
                done[rule.id].remove(match)
    return result


def _amount(tx: Transaction, rule: RecurringTransaction) -> float:
    """Montant de l'opération dans la devise de la récurrence, si la banque le donne."""
    return tx.original_amount if tx.currency == rule.currency and tx.original_amount else tx.amount


def _labels(tx: Transaction) -> tuple[str, ...]:
    return tuple(dict.fromkeys(label for label in (tx.original_merchant, tx.merchant) if label))


@dataclass
class _Board:
    pending: dict[tuple[int, date], Pending]
    operations: dict[int, Transaction]
    matches: list[calc.Match]


def _board(db: Session, now: datetime, items: list[Pending]) -> _Board:
    if not items:
        return _Board({}, {}, [])
    since = min(p.due for p in items) - BEFORE
    groups: dict[tuple[int, str], list[Pending]] = defaultdict(list)  # montants comparés dans la devise de la récurrence
    for item in items:
        groups[(item.rule.account_id, item.rule.currency)].append(item)
    operations = repo.free_operations(db, {account_id for account_id, _ in groups}, _day(since), end_of_today())
    decisions = [calc.Decision(d.recurring_transaction_id, d.label_key, d.amount, d.accepted)
                 for d in repo.decisions(db, {p.rule.id for p in items})]
    matches: list[calc.Match] = []
    for (account_id, _currency), mine in groups.items():
        ops = [calc.Operation(t.id, t.date.date(), t.type, _amount(t, mine[0].rule), _labels(t))
               for t in operations if t.account_id == account_id]
        matches += calc.propose([p.expectation() for p in mine], ops, decisions, now.date())
    return _Board({(p.rule.id, p.due.date()): p for p in items}, {t.id: t for t in operations}, matches)


def _attach(item: Pending, tx: Transaction, connected: set[int]) -> None:
    """Rattache l'opération à la récurrence ; ni son montant ni son libellé ne changent."""
    rule = item.rule
    tx.recurring_transaction_id, tx.is_recurring = rule.id, True
    if tx.category_id is None:
        tx.category_id = rule.category_id
    rule.last_generated_date = max(rule.last_generated_date or item.due, item.due)
    if item.month is not None:
        item.month.is_generated, item.month.generated_at = True, utcnow_naive()
    dest = rule.transfer_to_account_id
    if dest is not None and dest not in connected and tx.type == "Sortie" and not (tx.is_transfer or tx.is_transfer_ignored):
        tx.transfer_credit_due = transfer_credit_date(tx.date, rule.transfer_credit_day)


def _link_connected_transfers(db: Session, now: datetime, connected: set[int]) -> int:
    """Virement entre deux comptes reliés : ses deux opérations de banque sont liées entre elles."""
    dests = {r.id: r.transfer_to_account_id for r in repo.tracked_rules(db, connected) if r.transfer_to_account_id in connected}
    linked = 0
    for sortie in repo.transfers_to_link(db, dests, now - LOOKBACK) if dests else []:
        dest = dests.get(sortie.recurring_transaction_id or 0)
        if dest is None:
            continue
        credits = repo.free_credits(db, dest, sortie.amount, _day(sortie.date - BEFORE), _day(sortie.date + AFTER))
        if len(credits) == 1:  # plusieurs : le Centre d'Actions propose le bon virement
            link_pair(db, sortie, credits[0], "regular", "recurring")
            db.flush()
            linked += 1
    return linked


async def match_expected(db: Session) -> int:
    """Rattache les opérations sûres, puis crée ou relie la contrepartie des virements. Renvoie le nombre rattaché."""
    now = now_local()
    connected = set(bank_repo.linked_since(db))
    if not connected:
        return 0
    board = _board(db, now, pending(db, now))
    sure = [m for m in board.matches if m.sure]
    for found in sure:
        _attach(board.pending[(found.rule_id, found.due)], board.operations[found.operation_id], connected)
    db.flush()
    linked = _link_connected_transfers(db, now, connected)
    if sure or linked:
        db.commit()
        logger.info("Récurrences reconnues : %s, virements reliés : %s", len(sure), linked)
    await credit_pending_transfers(db, now)
    return len(sure)


def attach_confirmed(db: Session) -> int:
    """Compte non relié : les opérations importées ou saisies rejoignent la récurrence dont le libellé est confirmé.

    Sans ce lien, une récurrence créée depuis une détection passerait pour arrêtée. Jamais de question ici."""
    now = now_local()
    linked = bank_repo.linked_since(db)
    rules = [r for r in repo.confirmed_rules(db) if r.account_id not in linked]
    paid = report_repo.last_occurrences(db, [r.id for r in rules]) if rules else {}
    items: list[Pending] = []
    for rule in rules:
        last = paid.get(rule.id)
        start = max(_day(last) + AFTER + timedelta(days=1) if last else rule.start_date, _day(now - CONFIRMED_LOOKBACK))
        items += [Pending(rule, due, rule.amount, tolerance=PRICE_STEP)
                  for due in get_recurring_occurrences(rule, start, now + BEFORE + timedelta(days=1))]
    board = _board(db, now, items)
    sure = [m for m in board.matches if m.sure]
    for found in sure:
        _attach(board.pending[(found.rule_id, found.due)], board.operations[found.operation_id], set(linked))
    if sure:
        db.commit()
    return len(sure)


def missing_action_id(rule_id: int, due: date) -> str:
    return f"recurring-missing-{rule_id}-{due.isoformat()}"


def _operation(rule: RecurringTransaction, due: date, expected: float, tx: Transaction, salary: bool) -> ExpectedOperation:
    amount = _amount(tx, rule)
    tolerance = calc.SALARY_TOLERANCE if salary else calc.TOLERANCE
    return ExpectedOperation(
        recurring_id=rule.id, recurring_name=rule.name, due_date=due, expected_amount=round(expected, 2),
        currency=rule.currency, transaction_id=tx.id, transaction_date=tx.date.date(), label=_labels(tx)[0],
        amount=round(amount, 2), amount_changed=not calc.within(amount, expected, tolerance), can_update_amount=not salary)


def read_expected(db: Session) -> ExpectedRecurringRead:
    """Ce qui attend une réponse, ce qui n'est pas arrivé, et ce qui a été reconnu récemment (lecture seule)."""
    now = now_local()
    rules = {r.id: r for r in tracked_rules(db)}
    board = _board(db, now, pending(db, now))
    dismissed = audit_repo.dismissed_ids(db)
    found = {(m.rule_id, m.due) for m in board.matches}
    questions = [_operation(p.rule, p.due.date(), p.amount, board.operations[m.operation_id], p.salary)
                 for m in board.matches if not m.sure and (p := board.pending[(m.rule_id, m.due)])]
    missing = [MissingRecurring(recurring_id=p.rule.id, recurring_name=p.rule.name, due_date=p.due.date(),
                                expected_amount=round(p.amount, 2), currency=p.rule.currency,
                                action_id=missing_action_id(p.rule.id, p.due.date()))
               for key, p in board.pending.items() if key not in found and p.due.date() + AFTER < now.date()
               and missing_action_id(*key) not in dismissed]
    salaries = repo.salary_configs(db)
    linked = bank_repo.linked_since(db)
    recognized = [_operation(rule, t.date.date(), rule.amount, t, rule.id in salaries)
                  for t in reversed(repo.realized(db, rules, _day(now - timedelta(days=RECOGNIZED_DAYS))) if rules else [])
                  if (rule := rules.get(t.recurring_transaction_id or 0)) and t.account_id == rule.account_id
                  and t.date >= _day(linked[rule.account_id]) - BEFORE and _from_bank(t)]
    return ExpectedRecurringRead(tracked_recurring_ids=sorted(rules), questions=questions, missing=missing,
                                 recognized=recognized)


def _from_bank(tx: Transaction) -> bool:
    return bool(tx.external_ref or tx.bank_merge or tx.import_key)


def _decide(db: Session, rule: RecurringTransaction, tx: Transaction, accepted: bool) -> None:
    """Retient la réponse ; elle remplace une réponse contraire au même libellé et à un montant voisin."""
    amount = _amount(tx, rule)
    keys = {key for label in _labels(tx) if (key := calc.label_key(label))}
    for old in repo.decisions(db, [rule.id]):
        same = any(calc.same_label(old.label_key, key) for key in keys)
        if same and calc.within(amount, old.amount, calc.TOLERANCE):
            repo.delete(db, old)
    for key in keys:
        repo.add(db, RecurringDecision(recurring_transaction_id=rule.id, label_key=key[:255], amount=amount, accepted=accepted))


def _require_transaction(db: Session, transaction_id: int) -> Transaction:
    tx = tx_repo.get(db, transaction_id)
    if tx is None:
        raise NotFoundError(tr("errors.transaction_not_found"))
    return tx


async def answer(db: Session, recurring_id: int, payload: ExpectedAnswer) -> ExpectedRecurringRead:
    """Réponse à une question : oui rattache l'opération, non l'écarte ; les deux servent pour les mois suivants."""
    tx = _require_transaction(db, payload.transaction_id)
    day = tx.date.date()
    candidates = [p for p in pending(db, now_local()) if p.rule.id == recurring_id and p.rule.account_id == tx.account_id
                  and p.rule.type == tx.type and calc.in_window(day, p.due.date())]
    if not candidates or tx.recurring_transaction_id is not None:
        raise BusinessRuleError(tr("errors.expected_not_pending"))
    item = min(candidates, key=lambda p: abs((p.due.date() - day).days))
    _decide(db, item.rule, tx, payload.accepted)
    if payload.accepted:
        _attach(item, tx, set(bank_repo.linked_since(db)))
        if payload.update_amount and not item.salary:
            item.rule.amount = _amount(tx, item.rule)
    db.commit()
    await match_expected(db)
    return read_expected(db)


def detach(db: Session, transaction_id: int) -> ExpectedRecurringRead:
    """« Ce n'est pas ça » sur une opération reconnue : détachée, et l'échéance redevient attendue."""
    tx = _require_transaction(db, transaction_id)
    rule = next((r for r in tracked_rules(db) if r.id == tx.recurring_transaction_id), None)
    if rule is None:
        raise BusinessRuleError(tr("errors.expected_not_recognized"))
    if tx.is_transfer:
        raise BusinessRuleError(tr("errors.expected_unlink_transfer_first"))
    _decide(db, rule, tx, accepted=False)
    tx.recurring_transaction_id, tx.is_recurring, tx.transfer_credit_due = None, False, None
    reopened = _day(tx.date) - AFTER - timedelta(days=1)
    rule.last_generated_date = min(rule.last_generated_date or reopened, reopened)
    db.commit()
    return read_expected(db)
