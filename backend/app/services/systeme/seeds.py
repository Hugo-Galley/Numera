from sqlalchemy.orm import Session

from app.domain.category_roles import suggested_role
from app.models.category import Category
from app.repositories.systeme import seeds as seeds_repo
from app.services.budget.category_groups import ensure_groups

DEFAULT_CATEGORIES = [
    # (name, type, group)
    ("Abonnement", "depense", "Fixe"),
    ("Achat divers", "depense", "Vie courante"),
    ("Nourriture", "depense", "Vie courante"),
    ("Sortie", "depense", "Loisirs"),
    ("Cadeaux (emis)", "depense", "Autres"),
    ("Don", "depense", "Autres"),
    ("Sport", "depense", "Loisirs"),
    ("Categorie", "depense", None),
    ("Remboursement (recu)", "revenu", None),
    ("Salaire", "revenu", None),
    ("Revenus supplementaires", "revenu", None),
    ("Dividendes", "revenu", None),
]


def seed_default_categories(db: Session) -> int:
    """Catégories de départ d'une installation neuve. Une base qui en a déjà n'est jamais modifiée : un groupe
    supprimé ou retiré d'une catégorie ne revient pas au redémarrage."""
    if seeds_repo.has_categories(db):
        return 0
    groups = ensure_groups(db, (group for _, _, group in DEFAULT_CATEGORIES))
    for name, category_type, group in DEFAULT_CATEGORIES:
        db.add(Category(name=name, type=category_type, category_group=groups[group], role=suggested_role(name)))
    db.commit()
    return len(DEFAULT_CATEGORIES)


def seed_all(db: Session) -> None:
    seed_default_categories(db)
