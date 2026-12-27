"""Ce qu'un agent peut modifier : chaque action réutilise le service de l'interface, sous journal (`recorder.record`)."""
from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleError, NotFoundError
from app.core.i18n import tr
from app.core.sync_bridge import run_async
from app.domain.finance import normalize_transaction_type
from app.integrations.currency import get_exchange_rates
from app.models.transaction import Transaction
from app.repositories.comptes import accounts as account_repo
from app.repositories.systeme import agent_edits as repo
from app.schemas.agent_edits import (
    AgentAliasCreate,
    AgentCategoryCreate,
    AgentCategoryUpdate,
    AgentEditResult,
    AgentIdentity,
    AgentMerchantCreate,
    AgentMerchantUpdate,
    AgentRuleCreate,
    AgentRuleUpdate,
    AgentTagCreate,
    AgentTagUpdate,
    AgentTransactionsUpdate,
    AgentTransactionUpdate,
)
from app.schemas.transaction import TransactionBulkUpdate, TransactionUpdate
from app.services.budget import categories, categorization_rules, merchants, tags, transaction_writes
from app.services.budget.transactions import require as require_transaction
from app.services.comptes import exchange_rates
from app.services.systeme.agent_edits.recorder import record


def _ensure_exist(db: Session, entity: str, ids: list[int]) -> None:
    missing = repo.missing_ids(db, entity, ids)
    if missing:
        raise NotFoundError(tr("agent_edits.not_found", ids=", ".join(map(str, missing))))


def _ensure_references(db: Session, category_id: int | None, merchant_id: int | None = None, tag_ids: list[int] | None = None) -> None:
    """Un identifiant inventé est refusé avec son numéro, au lieu d'être ignoré ou rejeté par la base."""
    for entity, ids in (("categories", [category_id]), ("merchants", [merchant_id]), ("tags", tag_ids or [])):
        _ensure_exist(db, entity, [i for i in ids if i is not None])


def _ensure_no_initial_balance(db: Session, ids: list[int], new_type: str | None = None) -> None:
    target = None
    if new_type is not None:
        try:
            target = normalize_transaction_type(new_type)
        except ValueError as exc:
            raise BusinessRuleError(str(exc)) from exc
    if target == "Solde Initial" or repo.has_initial_balance(db, ids):
        raise BusinessRuleError(tr("agent_edits.initial_balance"))


async def _load_rates(db: Session, tx: Transaction, payload: AgentTransactionUpdate) -> None:
    """Taux dont la modification aura besoin, demandés avant de prendre le verrou de la base."""
    await get_exchange_rates("EUR")
    account = account_repo.get(db, tx.account_id)
    entered = payload.currency or tx.currency
    if account is None or entered == account.currency:
        return
    for currency in (entered, account.currency):
        await exchange_rates.get_historical_rate(db, (payload.date or tx.date).date(), currency)


def edit_transaction(db: Session, agent: AgentIdentity, transaction_id: int, payload: AgentTransactionUpdate, dry_run: bool) -> AgentEditResult:
    tx = require_transaction(db, transaction_id)
    _ensure_no_initial_balance(db, [transaction_id], payload.type)
    _ensure_references(db, payload.category_id, payload.merchant_id, payload.tag_ids)
    run_async(_load_rates(db, tx, payload))
    subject = tx.merchant
    db.commit()  # taux trouvés gardés en cache
    update = TransactionUpdate(**payload.model_dump(exclude_unset=True))
    return record(db, agent, "transaction_updated", subject, dry_run=dry_run,
                  operation=lambda s: run_async(transaction_writes.update_transaction(s, transaction_id, update)))


def edit_transactions(db: Session, agent: AgentIdentity, payload: AgentTransactionsUpdate, dry_run: bool) -> AgentEditResult:
    _ensure_exist(db, "transactions", payload.ids)
    _ensure_no_initial_balance(db, payload.ids)
    _ensure_references(db, payload.category_id, payload.merchant_id, payload.tag_ids)
    update = TransactionBulkUpdate(**payload.model_dump(exclude_unset=True))
    return record(db, agent, "transactions_updated", None, dry_run=dry_run,
                  operation=lambda s: transaction_writes.bulk_update_transactions(s, update))


def _name(db: Session, entity: str, row_id: int) -> str | None:
    """Nom actuel de la ligne ; absente, le service appelé répondra 404."""
    found = repo.row(db, entity, row_id)
    return None if found is None else getattr(found, "name", None) or getattr(found, "pattern", None)


def create_category(db: Session, agent: AgentIdentity, payload: AgentCategoryCreate, dry_run: bool) -> AgentEditResult:
    return record(db, agent, "category_created", payload.name, lambda s: categories.create_category(s, payload), dry_run=dry_run)


def edit_category(db: Session, agent: AgentIdentity, category_id: int, payload: AgentCategoryUpdate, dry_run: bool) -> AgentEditResult:
    return record(db, agent, "category_updated", _name(db, "categories", category_id),
                  lambda s: categories.update_category(s, category_id, payload), dry_run=dry_run)


def create_tag(db: Session, agent: AgentIdentity, payload: AgentTagCreate, dry_run: bool) -> AgentEditResult:
    return record(db, agent, "tag_created", payload.name, lambda s: tags.create_tag(s, payload), dry_run=dry_run)


def edit_tag(db: Session, agent: AgentIdentity, tag_id: int, payload: AgentTagUpdate, dry_run: bool) -> AgentEditResult:
    return record(db, agent, "tag_updated", _name(db, "tags", tag_id), lambda s: tags.update_tag(s, tag_id, payload), dry_run=dry_run)


def create_merchant(db: Session, agent: AgentIdentity, payload: AgentMerchantCreate, dry_run: bool) -> AgentEditResult:
    _ensure_references(db, payload.category_id)
    return record(db, agent, "merchant_created", payload.name, lambda s: merchants.create_merchant(s, payload), dry_run=dry_run)


def edit_merchant(db: Session, agent: AgentIdentity, merchant_id: int, payload: AgentMerchantUpdate, dry_run: bool) -> AgentEditResult:
    _ensure_references(db, payload.category_id)
    return record(db, agent, "merchant_updated", _name(db, "merchants", merchant_id),
                  lambda s: merchants.update_merchant(s, merchant_id, payload), dry_run=dry_run)


def add_alias(db: Session, agent: AgentIdentity, merchant_id: int, payload: AgentAliasCreate, dry_run: bool) -> AgentEditResult:
    return record(db, agent, "alias_added", _name(db, "merchants", merchant_id),
                  lambda s: merchants.add_alias(s, merchant_id, payload), dry_run=dry_run)


def create_rule(db: Session, agent: AgentIdentity, payload: AgentRuleCreate, dry_run: bool) -> AgentEditResult:
    _ensure_references(db, payload.category_id)
    return record(db, agent, "rule_created", payload.pattern, lambda s: categorization_rules.create_rule(s, payload), dry_run=dry_run)


def edit_rule(db: Session, agent: AgentIdentity, rule_id: int, payload: AgentRuleUpdate, dry_run: bool) -> AgentEditResult:
    _ensure_references(db, payload.category_id)
    return record(db, agent, "rule_updated", _name(db, "categorization_rules", rule_id),
                  lambda s: categorization_rules.update_rule(s, rule_id, payload), dry_run=dry_run)


def apply_rules(db: Session, agent: AgentIdentity, dry_run: bool) -> AgentEditResult:
    return record(db, agent, "rules_applied", None, categorization_rules.apply_rules_to_transactions, dry_run=dry_run)
