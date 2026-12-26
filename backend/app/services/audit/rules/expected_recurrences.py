"""Récurrences d'un compte relié à une banque : une question par opération à confirmer, une alerte par échéance qui
n'est pas arrivée (`services/budget/expected.py`)."""
from app.core.i18n import format_currency, format_date, tr
from app.schemas.insight import ActionItem
from app.services.audit.context import AuditContext
from app.services.budget.expected import read_expected


def detect(ctx: AuditContext) -> list[ActionItem]:
    found = read_expected(ctx.db)
    actions = [ActionItem(
        id=f"recurring-question-{q.recurring_id}-{q.transaction_id}",
        type="audit",
        severity="medium",
        title=tr("audit.expected_recurring.title", name=q.recurring_name),
        description=tr("audit.expected_recurring.changed" if q.amount_changed else "audit.expected_recurring.description",
                       label=q.label, amount=format_currency(q.amount, q.currency), date=format_date(q.transaction_date),
                       expected=format_currency(q.expected_amount, q.currency)),
        action_label=tr("audit.expected_recurring.action"),
        action_type="modal_expected_recurring",
        metadata=q.model_dump(mode="json"),
    ) for q in found.questions]
    actions += [ActionItem(
        id=m.action_id,
        type="audit",
        severity="medium",
        title=tr("audit.missing_recurring.title", name=m.recurring_name),
        description=tr("audit.missing_recurring.description", date=format_date(m.due_date),
                       amount=format_currency(m.expected_amount, m.currency)),
        action_label=tr("audit.missing_recurring.action"),
        action_url="/recurring",
        action_type="link",
        metadata={"recurring_id": m.recurring_id},
    ) for m in found.missing]
    return actions
