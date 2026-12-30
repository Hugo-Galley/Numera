from sqlalchemy.orm import Session

from app.models.categorization_rule import CategorizationRule
from app.models.transaction import Transaction


def list_by_priority(db: Session) -> list[CategorizationRule]:
    return db.query(CategorizationRule).order_by(CategorizationRule.priority.desc(), CategorizationRule.id.desc()).all()


def list_for_application(db: Session) -> list[CategorizationRule]:
    """Ordre d'application : priorité décroissante ; à égalité, une règle limitée à un sens passe avant une règle
    générale (sinon l'ancienne règle générale la masquerait), puis la plus ancienne."""
    return (
        db.query(CategorizationRule)
        .order_by(CategorizationRule.priority.desc(), CategorizationRule.direction.is_(None), CategorizationRule.id)
        .all()
    )


def get(db: Session, rule_id: int) -> CategorizationRule | None:
    return db.query(CategorizationRule).filter(CategorizationRule.id == rule_id).first()


def add(db: Session, rule: CategorizationRule) -> None:
    db.add(rule)
    db.flush()


def delete(db: Session, rule: CategorizationRule) -> None:
    db.delete(rule)


def categorizable_transactions(db: Session) -> list[Transaction]:
    """Transactions auxquelles une règle peut s'appliquer : toutes sauf « Solde Initial ». Un virement interne en fait
    partie, mais n'en reçoit que le marchand (`services/budget/categorization_rules.py`)."""
    return db.query(Transaction).filter(Transaction.type != "Solde Initial").all()
