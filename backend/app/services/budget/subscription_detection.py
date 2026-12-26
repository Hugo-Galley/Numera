"""Abonnements et dépenses récurrentes repérés dans les opérations, et réponse de l'utilisateur.

Source unique de la question du Centre d'Actions et des « Détections » des Échéances. Rien n'est stocké tant que
l'utilisateur n'a pas répondu. Règles de repérage : `domain/subscription_detection.py`."""
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any, cast

from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleError, NotFoundError
from app.core.i18n import tr
from app.core.logging import get_logger
from app.core.time import end_of_today, now_local
from app.domain import subscription_detection as calc
from app.domain.expected import DAYS_AFTER, TOLERANCE, label_key, within
from app.domain.subscription_prices import LOOKBACK_DAYS
from app.models.recurring_decision import RecurringDecision
from app.models.recurring_transaction import RecurringTransaction
from app.repositories.budget import expected as expected_repo
from app.repositories.budget import recurring as recurring_repo
from app.repositories.budget import subscription_detection as repo
from app.repositories.comptes import banking as bank_repo
from app.schemas.detected_subscription import DetectedAnswer, DetectedAnswerRead, DetectedSubscription

logger = get_logger(__name__)

TRANSFER_DAYS = 5  # écart entre le débit et le crédit d'un virement
KINDS = {"subscription": "subscriptions", "recurring": "other"}


@dataclass(frozen=True)
class _Found:
    series: calc.Series
    rows: list[Any]  # opérations de la série, de la plus ancienne à la plus récente

    @property
    def category(self) -> tuple[int | None, str | None]:
        return next(((r.category_id, r.category_name) for r in reversed(self.rows) if r.category_id), (None, None))

    @property
    def name(self) -> str:
        return str(self.rows[-1].merchant_name or calc.display_name(self.rows[-1].merchant))


def _price(row: Any) -> tuple[float, str]:
    """Prix d'origine et sa devise : un abonnement en dollars est stable en dollars, pas en euros."""
    if row.original_amount and row.currency != row.account_currency:
        return row.original_amount, row.currency
    return row.amount, row.account_currency


def _payment(row: Any) -> calc.Payment:
    amount, currency = _price(row)
    return calc.Payment(row.id, row.account_id, row.date.date(), row.original_merchant or row.merchant, amount, currency,
                        row.amount, row.is_subscription_ignored)


def _known_rules(db: Session) -> list[calc.KnownRule]:
    labels: dict[int, list[str]] = defaultdict(list)
    for rule_id, key in repo.confirmed_labels(db):
        labels[rule_id].append(key)
    return [calc.KnownRule(r.account_id, r.name, r.amount, r.currency, r.frequency, r.day_of_month or r.start_date.day,
                           r.is_active, tuple(labels[r.id])) for r in repo.expense_rules(db)]


def _without_transfers(db: Session, found: list[calc.Series]) -> list[calc.Series]:
    """Écarte les virements internes que rien ne relie encore."""
    recent = [p for s in found for p in s.payments[-2:]]
    if not recent:
        return []
    since = datetime.combine(min(p.day for p in recent), time.min) - timedelta(days=TRANSFER_DAYS)
    received: dict[float, list[tuple[int, date]]] = defaultdict(list)
    for row in repo.credits(db, {p.debit for p in recent}, since):
        received[round(row.amount, 2)].append((row.account_id, row.date.date()))

    def has_credit(payment: calc.Payment) -> bool:
        return any(account_id != payment.account_id and abs((day - payment.day).days) <= TRANSFER_DAYS
                   for account_id, day in received[round(payment.debit, 2)])

    return [s for s in found if not calc.is_mirrored(s, has_credit)]


def _detect(db: Session, account_id: int | None) -> list[_Found]:
    now = now_local()
    rows = repo.free_payments(db, now - timedelta(days=LOOKBACK_DAYS), end_of_today(), account_id)
    found = calc.find_series([_payment(row) for row in rows], now.date())
    if not found:
        return []
    rules = _known_rules(db)
    refusals = [calc.Refusal(r.account_id, r.original_merchant or r.merchant, _price(r)[0]) for r in repo.refused_payments(db)]
    found = [s for s in found if not calc.is_refused(s, refusals) and not any(calc.is_covered(s, r) for r in rules)]
    by_id = {row.id: row for row in rows}
    kept = [_Found(s, [by_id[p.id] for p in s.payments]) for s in _without_transfers(db, found)]
    return sorted(kept, key=lambda f: (f.name.lower(), f.series.key))


def _read(found: _Found) -> DetectedSubscription:
    series, last = found.series, found.series.last
    return DetectedSubscription(
        key=series.key, account_id=series.account_id, account_name=found.rows[-1].account_name, name=found.name,
        amount=round(last.amount, 2), currency=last.currency,
        amount_varies=not within(series.payments[-2].amount, last.amount, 0.0),
        frequency=cast(Any, series.frequency), occurrences=len(series.payments), last_date=last.day,
        category_name=found.category[1])


def detect_subscriptions(db: Session, account_id: int | None = None) -> list[DetectedSubscription]:
    """Séries à confirmer, sur mes comptes actifs (lecture seule)."""
    return [_read(found) for found in _detect(db, account_id)]


def _remember_labels(db: Session, rule_id: int, found: _Found) -> None:
    """Libellés confirmés, avec leurs montants : les prochains paiements sont reconnus sans question."""
    kept: list[tuple[str, float]] = []
    for row, payment in zip(reversed(found.rows), reversed(found.series.payments), strict=True):
        for label in (row.original_merchant, row.merchant):
            key = label_key(label or "")[:255]
            if key and not any(key == k and within(payment.amount, amount, TOLERANCE) for k, amount in kept):
                kept.append((key, payment.amount))
    for key, amount in kept:
        expected_repo.add(db, RecurringDecision(
            recurring_transaction_id=rule_id, label_key=key, amount=amount, accepted=True))


def _create_rule(db: Session, found: _Found, kind: str) -> RecurringTransaction:
    """Récurrence déjà à jour : ni les paiements passés ni une échéance manquée ne sont générés ou réclamés."""
    now, last = now_local(), found.series.last
    start, day = calc.schedule(found.series, now.date())
    # Compte relié : une échéance d'il y a moins d'une semaine peut encore arriver de la banque
    settled = now - timedelta(days=DAYS_AFTER) if found.series.account_id in bank_repo.linked_since(db) else now
    first = datetime.combine(start, time.min)
    paid = min(first, datetime.combine(now.date(), time.min))
    rule = RecurringTransaction(
        account_id=found.series.account_id, name=found.name[:120], type="Sortie", amount=round(last.amount, 2),
        currency=last.currency, category_id=found.category[0], frequency=found.series.frequency, day_of_month=day,
        start_date=first, last_generated_date=max(paid, settled), is_active=True, auto_generate=False, kind=kind)
    recurring_repo.add(db, rule)
    return rule


def answer_detected(db: Session, payload: DetectedAnswer) -> DetectedAnswerRead:
    """Oui (abonnement ou autre récurrence) crée la récurrence et y rattache le passé ; non écarte la série pour de bon."""
    # Verrou avant toute lecture : une seconde réponse simultanée attend ici, puis ne retrouve plus la série
    if not repo.lock_account(db, payload.account_id):
        raise NotFoundError(tr("errors.account_not_found"))
    found = next((f for f in _detect(db, payload.account_id) if f.series.key == payload.key), None)
    if found is None:
        raise BusinessRuleError(tr("errors.detected_not_pending"))
    transactions = repo.transactions(db, [p.id for p in found.series.payments])
    rule_id = None
    if payload.answer == "no":
        for tx in transactions:
            tx.is_subscription_ignored = True
    else:
        rule_id = _create_rule(db, found, KINDS[payload.answer]).id
        for tx in transactions:
            tx.recurring_transaction_id, tx.is_recurring = rule_id, True
        _remember_labels(db, rule_id, found)
    db.commit()
    logger.info("Dépense récurrente repérée : réponse « %s », %s opérations", payload.answer, len(transactions))
    return DetectedAnswerRead(recurring_id=rule_id)
