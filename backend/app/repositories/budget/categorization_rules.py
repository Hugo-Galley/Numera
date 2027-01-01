from sqlalchemy import and_
from sqlalchemy.orm import Session

from app.models.categorization_rule import CategorizationRule
from app.models.category import Category
from app.models.transaction import Transaction


def list_by_priority(db: Session) -> list[CategorizationRule]:
    return db.query(CategorizationRule).order_by(CategorizationRule.priority.desc(), CategorizationRule.id.desc()).all()


def list_for_application(db: Session) -> list[CategorizationRule]:
    """Ordre d'application : priorité décroissante ; à égalité, une règle limitée à un sens (ou de remboursement, qui en
    remplace deux) passe avant une règle générale (sinon l'ancienne règle générale la masquerait), puis la plus ancienne."""
    general = and_(CategorizationRule.direction.is_(None), CategorizationRule.is_reimbursement.is_(False))
    return (
        db.query(CategorizationRule)
        .order_by(CategorizationRule.priority.desc(), general, CategorizationRule.id)
        .all()
    )


def get(db: Session, rule_id: int) -> CategorizationRule | None:
    return db.query(CategorizationRule).filter(CategorizationRule.id == rule_id).first()


def name_used_elsewhere(db: Session, name: str, rule_id: int) -> bool:
    return db.query(CategorizationRule.id).filter(CategorizationRule.merchant_name == name, CategorizationRule.id != rule_id).first() is not None


def reimbursement_categories(db: Session) -> list[Category]:
    """Catégories de rôle `remboursement`, les archivées en dernier, puis la plus ancienne d'abord."""
    return db.query(Category).filter(Category.role == "remboursement").order_by(Category.archived, Category.id).all()


def reimbursement_category_ids(db: Session) -> dict[str, int]:
    """Type de catégorie (`revenu`, `depense`) → catégorie de remboursement à donner : la plus ancienne non archivée."""
    return {c.type: c.id for c in reversed(reimbursement_categories(db)) if not c.archived}


def add(db: Session, rule: CategorizationRule) -> None:
    db.add(rule)
    db.flush()


def delete(db: Session, rule: CategorizationRule) -> None:
    db.delete(rule)


def categorizable_transactions(db: Session) -> list[Transaction]:
    """Transactions auxquelles une règle peut s'appliquer : toutes sauf « Solde Initial ». Un virement interne en fait
    partie, mais n'en reçoit que le marchand (`services/budget/categorization_rules.py`)."""
    return db.query(Transaction).filter(Transaction.type != "Solde Initial").all()
