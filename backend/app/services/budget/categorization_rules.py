from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import InvalidOperationError, NotFoundError
from app.core.i18n import tr
from app.domain.categorization import rule_for_transaction
from app.models.categorization_rule import CategorizationRule
from app.models.transaction import Transaction
from app.repositories.budget import categorization_rules as repo
from app.schemas.categorization_rule import CategorizationRuleCreate, CategorizationRuleUpdate
from app.services.budget import merchants as merchant_service
from app.services.budget import reimbursements as remb
from app.services.budget.balances import recalculate_running_balances
from app.services.budget.splits import check_split_compatible


def _require(db: Session, rule_id: int) -> CategorizationRule:
    rule = repo.get(db, rule_id)
    if not rule:
        raise NotFoundError(tr("errors.rule_not_found"))
    return rule


def list_rules(db: Session) -> list[CategorizationRule]:
    return repo.list_by_priority(db)


def create_rule(db: Session, payload: CategorizationRuleCreate) -> CategorizationRule:
    rule = CategorizationRule(**payload.model_dump())
    repo.add(db, rule)
    db.commit()
    db.refresh(rule)
    return rule


def update_rule(db: Session, rule_id: int, payload: CategorizationRuleUpdate) -> CategorizationRule:
    rule = _require(db, rule_id)
    data = payload.model_dump(exclude_unset=True)
    if data.get("pattern", "") is None:  # colonne NOT NULL : un `null` explicite est ignoré
        del data["pattern"]
    if data.get("priority", 0) is None:
        del data["priority"]
    for key, value in data.items():
        setattr(rule, key, value)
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


def _apply_rule(db: Session, tx: Transaction, rule: CategorizationRule) -> tuple[bool, bool]:
    """Applique une règle à une transaction : (modifiée, solde à recalculer). Un virement interne n'en reçoit que le
    marchand : sa catégorie et son type ne dépendent pas des règles."""
    if tx.is_transfer:
        return _set_merchant(db, tx, rule), False
    changed = balance_changed = False
    if rule.category_id and tx.category_id is None:
        tx.category_id = rule.category_id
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


def apply_rules_to_transactions(db: Session) -> dict[str, Any]:
    """Applique les règles aux transactions existantes.

    Une catégorie déjà posée n'est jamais écrasée ; les « Solde Initial » ne sont pas touchés, les virements
    internes ne reçoivent que le marchand. Changements et recalcul des soldes sont validés ensemble (rollback sinon).
    """
    rules = repo.list_for_application(db)
    if not rules:
        return {"modified_count": 0}

    modified_count = 0
    affected_balance_account_ids = set()
    for tx in repo.categorizable_transactions(db):
        rule = rule_for_transaction(rules, tx)  # seule la première règle par priorité s'applique
        if rule is None:
            continue
        changed, balance_changed = _apply_rule(db, tx, rule)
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
