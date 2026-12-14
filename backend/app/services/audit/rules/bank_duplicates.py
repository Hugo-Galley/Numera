"""Opérations de la synchro bancaire importées dans le doute : doublon possible d'une saisie
(`services/budget/bank_merge.py`). Une action par opération : « C'est la même » ou « Garder les deux »."""
from app.core.i18n import format_currency, format_date, tr
from app.domain.transactions import tx_sample
from app.repositories.analytics import audit as repo
from app.schemas.insight import ActionItem
from app.services.audit.context import AuditContext


def detect(ctx: AuditContext) -> list[ActionItem]:
    actions: list[ActionItem] = []
    for bank in repo.possible_bank_duplicates(ctx.db):
        manual = bank.possible_duplicate_of
        if manual is None:
            continue
        actions.append(ActionItem(
            id=f"bank-duplicate-{bank.id}",
            type="audit",
            severity="medium",
            title=tr("audit.bank_duplicate.title"),
            description=tr(
                "audit.bank_duplicate.description", bank=bank.original_merchant or bank.merchant,
                amount=format_currency(bank.amount, bank.currency), bank_date=format_date(bank.date),
                manual=manual.merchant, manual_date=format_date(manual.date),
            ),
            action_label=tr("audit.bank_duplicate.action"),
            action_type="modal_bank_duplicate",
            metadata={"bank_id": bank.id, "manual_id": manual.id},
            samples=[tx_sample(bank), tx_sample(manual)],
        ))
    return actions
