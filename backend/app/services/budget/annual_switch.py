"""Passage d'un abonnement mensuel à un paiement annuel : simulation puis bascule de la récurrence."""
from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleError
from app.core.i18n import tr
from app.domain.annual_switch import simulate_annual_switch
from app.models.recurring_transaction import RecurringTransaction
from app.schemas.annual_switch import AnnualSwitchRequest, AnnualSwitchSimulation
from app.services.budget.recurring_transactions import _generate_now, _require, attach_security_names


def _require_monthly(db: Session, rule_id: int) -> RecurringTransaction:
    rule = _require(db, rule_id)
    if rule.frequency != "monthly":
        raise BusinessRuleError(tr("errors.annual_switch_needs_monthly"))
    return rule


def simulate(db: Session, rule_id: int, annual_amount: float, remaining_amount: float) -> AnnualSwitchSimulation:
    rule = _require_monthly(db, rule_id)
    sim = simulate_annual_switch(float(rule.amount), annual_amount, remaining_amount)
    return AnnualSwitchSimulation(
        recurring_id=rule.id, name=rule.name, currency=rule.currency, monthly_amount=float(rule.amount),
        annual_amount=annual_amount, remaining_amount=remaining_amount, **vars(sim),
    )


async def switch_to_annual(db: Session, rule_id: int, data: AnnualSwitchRequest) -> RecurringTransaction:
    """La même récurrence devient annuelle : prix annuel, premier paiement à `switch_date`, puis chaque année.

    L'historique mensuel reste rattaché à la récurrence ; `frequency_changed_at` l'écarte de la détection
    des hausses de prix. Les échéances déjà générées ne sont pas touchées.
    """
    rule = _require_monthly(db, rule_id)
    rule.frequency = "yearly"
    rule.amount = data.annual_amount
    rule.start_date = data.switch_date
    rule.day_of_month = data.switch_date.day
    rule.excluded_months = None
    rule.frequency_changed_at = data.switch_date
    db.commit()
    db.refresh(rule)
    await _generate_now(db, rule)
    attach_security_names(db, [rule])
    return rule
