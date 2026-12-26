"""Dépenses récurrentes repérées dans les opérations : « c'est un abonnement ? ».

Titre et description ne citent ni date ni nombre de paiements : un nouveau prélèvement ne renvoie pas la notification."""
from app.core.i18n import format_currency, tr
from app.schemas.insight import ActionItem
from app.services.audit.context import AuditContext
from app.services.budget.subscription_detection import detect_subscriptions

_EVERY = {"monthly": "audit.every.monthly", "quarterly": "audit.every.quarterly", "yearly": "audit.every.yearly"}


def detect(ctx: AuditContext) -> list[ActionItem]:
    return [ActionItem(
        id=f"subscription-question-{found.key}",
        type="subscription",
        severity="low",
        title=tr("audit.detected_subscription.title_varies" if found.amount_varies else "audit.detected_subscription.title",
                 name=found.name, amount=format_currency(found.amount, found.currency), every=tr(_EVERY[found.frequency])),
        description=tr("audit.detected_subscription.description", account=found.account_name),
        action_label=tr("audit.expected_recurring.action"),
        action_type="modal_detected_subscription",
        metadata=found.model_dump(mode="json"),
    ) for found in detect_subscriptions(ctx.db)]
