from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleError, ConflictError, InvalidOperationError, NotFoundError
from app.core.i18n import tr
from app.domain.categorization import REIMBURSEMENT_TYPES, rule_category, rule_for_transaction
from app.models.categorization_rule import CategorizationRule
from app.models.category import Category
from app.models.transaction import Transaction
from app.repositories.budget import categories as category_repo
from app.repositories.budget import categorization_rules as repo
from app.schemas.categorization_rule import CategorizationRuleCreate, CategorizationRuleUpdate
from app.services.budget import merchants as merchant_service
from app.services.budget import reimbursements as remb
from app.services.budget.balances import recalculate_running_balances
from app.services.budget.splits import check_split_compatible

_FIXED_BY_REIMBURSEMENT = ("category_id", "direction", "transaction_type")


def _require(db: Session, rule_id: int) -> CategorizationRule:
    rule = repo.get(db, rule_id)
    if not rule:
        raise NotFoundError(tr("errors.rule_not_found"))
    return rule


def list_rules(db: Session) -> list[CategorizationRule]:
    return repo.list_by_priority(db)


def _ensure_reimbursement_categories(db: Session) -> None:
    """Une catégorie de remboursement par sens : réactivée si elle est archivée, créée si elle n'existe pas."""
    known: dict[str, Category] = {}
    for category in repo.reimbursement_categories(db):
        known.setdefault(category.type, category)
    for category_type in REIMBURSEMENT_TYPES.values():
        if category_type in known:
            known[category_type].archived = False
            continue
        name = tr(f"categories.reimbursement.{category_type}")
        if category_repo.get_by_name(db, name):
            raise ConflictError(tr("errors.reimbursement_category_name_taken", name=name))
        category_repo.add(db, Category(name=name, type=category_type, role="remboursement"))


def _check_reimbursement(db: Session, rule: CategorizationRule, asked: dict[str, Any]) -> None:
    """Une règle de remboursement n'a ni catégorie, ni sens, ni type : les demander est un refus, les avoir s'efface."""
    if not rule.is_reimbursement:
        return
    if any(asked.get(f) is not None for f in _FIXED_BY_REIMBURSEMENT):
        raise BusinessRuleError(tr("errors.reimbursement_rule_fields"))
    for field in _FIXED_BY_REIMBURSEMENT:
        setattr(rule, field, None)
    _ensure_reimbursement_categories(db)


def create_rule(db: Session, payload: CategorizationRuleCreate) -> CategorizationRule:
    data = payload.model_dump()
    rule = CategorizationRule(**data)
    _check_reimbursement(db, rule, data)
    repo.add(db, rule)
    db.commit()
    db.refresh(rule)
    return rule


def _rename_past(db: Session, rule: CategorizationRule, old: str | None) -> None:
    """Nom affiché changé : les opérations passées suivent, sauf si l'ancien nom sert à une autre règle ou si le nouveau
    est déjà pris (l'utilisateur applique alors la règle à l'existant)."""
    if old and rule.merchant_name and old != rule.merchant_name and not repo.name_used_elsewhere(db, old, rule.id):
        merchant_service.rename_if_free(db, old, rule.merchant_name)


def update_rule(db: Session, rule_id: int, payload: CategorizationRuleUpdate) -> CategorizationRule:
    rule = _require(db, rule_id)
    data = payload.model_dump(exclude_unset=True)
    for field in ("patterns", "priority", "is_reimbursement"):  # colonnes NOT NULL : un `null` explicite est ignoré
        if field in data and data[field] is None:
            del data[field]
    old_name = rule.merchant_name
    for key, value in data.items():
        setattr(rule, key, value)
    _check_reimbursement(db, rule, data)
    _rename_past(db, rule, old_name)
    db.commit()
    db.refresh(rule)
    return rule


def delete_rule(db: Session, rule_id: int) -> None:
    repo.delete(db, _require(db, rule_id))
    db.commit()


def _set_merchant(db: Session, tx: Transaction, rule: CategorizationRule) -> bool:
    """Règle 7 : le libellé bancaire `merchant` n'est jamais modifié, la règle rattache le marchand canonique."""
    if not rule.merchant_name:
        return False
    merchant = merchant_service.get_or_create_by_name(db, rule.merchant_name)
    if tx.merchant_id == merchant.id:
        return False
    tx.merchant_id = merchant.id
    return True


def _apply_to(db: Session, tx: Transaction, rule: CategorizationRule, reimbursement_ids: dict[str, int]) -> tuple[bool, bool]:
    """Applique une règle à une transaction : (modifiée, solde à recalculer). Un virement interne n'en reçoit que le
    marchand : sa catégorie et son type ne dépendent pas des règles."""
    if tx.is_transfer:
        return _set_merchant(db, tx, rule), False
    changed = balance_changed = False
    category_id = rule_category(rule, tx.type, reimbursement_ids)
    if category_id and tx.category_id is None:
        tx.category_id = category_id
        changed = True
    # Une transaction qui porte des remboursements garde son type (cf. services/reimbursements.py)
    if rule.transaction_type and tx.type != rule.transaction_type and not remb.has_reimbursement(db, tx.id):
        try:
            check_split_compatible(tx, rule.transaction_type, tx.amount, tx.is_transfer)
        except InvalidOperationError:
            pass  # une dépense découpée garde son type (comme une saisie manuelle, il faut d'abord annuler le découpage)
        else:
            if rule.direction and tx.original_type is None:
                tx.original_type = tx.type  # saisie à la main : garder le sens que la règle vise
            tx.type = rule.transaction_type
            tx.is_exceptional = tx.is_exceptional and tx.type == "Sortie"
            changed = balance_changed = True
    return _set_merchant(db, tx, rule) or changed, balance_changed


def apply_rule(db: Session, rule_id: int) -> dict[str, Any]:
    """Applique une seule règle aux transactions existantes, là où elle l'emporte sur les autres."""
    _require(db, rule_id)
    return apply_rules_to_transactions(db, only=rule_id)


def apply_rules_to_transactions(db: Session, only: int | None = None) -> dict[str, Any]:
    """Applique les règles (ou la seule règle `only`) aux transactions existantes.

    Une catégorie déjà posée n'est jamais écrasée ; les « Solde Initial » ne sont pas touchés, les virements
    internes ne reçoivent que le marchand. Changements et recalcul des soldes sont validés ensemble (rollback sinon).
    """
    rules = repo.list_for_application(db)
    if not rules:
        return {"modified_count": 0}

    reimbursement_ids = repo.reimbursement_category_ids(db)
    modified_count = 0
    affected_balance_account_ids = set()
    for tx in repo.categorizable_transactions(db):
        rule = rule_for_transaction(rules, tx)  # seule la première règle par priorité s'applique
        if rule is None or (only is not None and rule.id != only):
            continue
        changed, balance_changed = _apply_to(db, tx, rule, reimbursement_ids)
        modified_count += changed
        if balance_changed:
            affected_balance_account_ids.add(tx.account_id)

    try:
        db.flush()
        for acc_id in affected_balance_account_ids:
            recalculate_running_balances(db, acc_id)
        db.commit()
    except Exception:
        db.rollback()
        raise

    return {"modified_count": modified_count}
