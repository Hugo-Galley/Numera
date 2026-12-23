"""Passage d'un abonnement mensuel à un paiement annuel : simulation puis bascule de la récurrence."""
from datetime import datetime, time, timedelta

from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleError
from app.core.i18n import tr
from app.core.time import today_local
from app.domain.annual_switch import annual_successor, simulate_annual_switch
from app.domain.finance import excluded_months_of, get_recurring_occurrences
from app.domain.recurring import generation_start
from app.domain.subscriptions import billed_months
from app.models.recurring_transaction import RecurringTransaction
from app.repositories.budget import recurring as repo
from app.schemas.annual_switch import AnnualSwitchRequest, AnnualSwitchSimulation
from app.services.budget.recurring_transactions import _generate_now, _require, attach_security_names


def _check_monthly(rule: RecurringTransaction) -> None:
    if rule.frequency != "monthly":
        raise BusinessRuleError(tr("errors.annual_switch_needs_monthly"))


def simulate(db: Session, rule_id: int, annual_amount: float, remaining_amount: float) -> AnnualSwitchSimulation:
    rule = _require(db, rule_id)
    _check_monthly(rule)
    months = billed_months(excluded_months_of(rule))
    sim = simulate_annual_switch(float(rule.amount), annual_amount, remaining_amount, months)
    return AnnualSwitchSimulation(
        recurring_id=rule.id, name=rule.name, currency=rule.currency, monthly_amount=float(rule.amount),
        annual_amount=annual_amount, remaining_amount=remaining_amount, billed_months=months, **vars(sim),
    )


def _check_switch(db: Session, rule: RecurringTransaction, first_payment: datetime) -> None:
    _check_monthly(rule)
    if annual_successor(rule, repo.yearly_rules(db, rule.account_id)) is not None:
        raise BusinessRuleError(tr("errors.annual_switch_already_planned"))
    if rule.end_date is not None and first_payment.date() > rule.end_date.date():
        raise BusinessRuleError(tr("errors.annual_switch_after_end"))


def _has_monthly_payments_before(rule: RecurringTransaction, first_payment: datetime) -> bool:
    """Des mensualités restent-elles à prélever avant le premier paiement annuel ?"""
    if not rule.is_active:
        return False
    since = generation_start(rule.start_date, rule.last_generated_date) if rule.auto_generate else datetime.combine(today_local(), time.min)
    return bool(get_recurring_occurrences(rule, since, first_payment))


async def switch_to_annual(db: Session, rule_id: int, data: AnnualSwitchRequest) -> RecurringTransaction:
    """Prix annuel, premier paiement à `switch_date`, puis chaque année. Renvoie la récurrence annuelle.

    Sans mensualité à prélever d'ici là, la même récurrence devient annuelle : l'historique mensuel lui reste rattaché.
    Sinon la formule mensuelle s'arrête la veille et une récurrence annuelle prend la suite (`annual_successor`).
    `frequency_changed_at` écarte les mensualités de la détection des hausses de prix. Les échéances déjà générées ne
    sont pas touchées.
    """
    first_payment = datetime.combine(data.switch_date.date(), time.min)
    rule = _require(db, rule_id)
    repo.lock_rule(db, rule.id)  # la tâche de fond ne génère pas la règle pendant qu'elle change de formule
    db.refresh(rule)
    try:
        _check_switch(db, rule, first_payment)
    except BusinessRuleError:
        db.rollback()  # rend le verrou
        raise
    annual = {
        "frequency": "yearly", "amount": data.annual_amount, "start_date": first_payment, "day_of_month": first_payment.day,
        "excluded_months": None, "frequency_changed_at": first_payment,
        # Un paiement antérieur à la dernière mensualité générée reste à générer
        "last_generated_date": None,
    }
    if _has_monthly_payments_before(rule, first_payment):
        values = {**repo.rule_values(rule), **annual}
        del values["id"]
        rule.end_date = first_payment - timedelta(days=1)
        rule = RecurringTransaction(**values)
        repo.add(db, rule)
    else:
        for field, value in annual.items():
            setattr(rule, field, value)
    db.commit()
    db.refresh(rule)
    await _generate_now(db, rule)
    attach_security_names(db, [rule])
    return rule
