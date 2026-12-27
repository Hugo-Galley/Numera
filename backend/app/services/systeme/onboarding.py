"""Onboarding du premier lancement : état et sections suivies dans `system_settings`, jeux de catégories de départ.

Un jeu de catégories n'ajoute que ce qui manque (jamais de suppression ni de modification), donc il peut être
rejoué sans risque sur une instance qui a déjà des données.
"""
from typing import Any

from sqlalchemy.orm import Session

from app.db.system_settings import get_setting, set_setting
from app.domain.category_roles import suggested_role
from app.models.category import Category
from app.repositories.systeme import onboarding as repo
from app.services.budget.category_groups import ensure_groups
from app.services.systeme.onboarding_presets import CATEGORY_PRESETS

STATUS_KEY = "onboarding.status"
FOCUS_KEY = "onboarding.focus"
ALL_FOCUS = ["budget", "investments", "loans", "savings"]

def get_onboarding(db: Session) -> dict[str, Any]:
    status = get_setting(db, STATUS_KEY, "pending")
    stored = get_setting(db, FOCUS_KEY)
    focus = [f for f in stored.split(",") if f in ALL_FOCUS] if stored else list(ALL_FOCUS)
    has_accounts = repo.has_accounts(db)
    return {
        "status": status,
        "focus": focus or list(ALL_FOCUS),
        "show_on_start": status == "pending" and not has_accounts,
        "has_accounts": has_accounts,
        "category_presets": [{"id": key, "count": len(items)} for key, items in CATEGORY_PRESETS.items()],
    }


def update_onboarding(db: Session, changes: dict[str, Any]) -> dict[str, Any]:
    if changes.get("status") is not None:
        set_setting(db, STATUS_KEY, changes["status"])
    if changes.get("focus") is not None:
        ordered = [f for f in ALL_FOCUS if f in changes["focus"]]
        set_setting(db, FOCUS_KEY, ",".join(ordered))
    db.commit()
    return get_onboarding(db)


def apply_category_preset(db: Session, preset: str) -> int:
    existing = repo.category_names(db)
    groups = ensure_groups(db, (group for name, _, group in CATEGORY_PRESETS[preset] if name not in existing))
    created = 0
    for name, category_type, group in CATEGORY_PRESETS[preset]:
        if name in existing:
            continue
        db.add(Category(name=name, type=category_type, category_group=groups[group], role=suggested_role(name)))
        created += 1
    db.commit()
    return created
