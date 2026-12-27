"""Groupes de catégories du Sankey : création, renommage, couleur, ordre, suppression."""
from collections.abc import Iterable

from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError
from app.core.i18n import tr
from app.domain.category_groups import display_order, group_key, moved
from app.models.category_group import CategoryGroup
from app.repositories.budget import category_groups as repo
from app.schemas.category_group import CategoryGroupCreate, CategoryGroupUpdate


def require_group(db: Session, group_id: int) -> CategoryGroup:
    group = repo.get(db, group_id)
    if not group:
        raise NotFoundError(tr("errors.category_group_not_found"), code="category_group_not_found", context={"group_id": group_id})
    return group


def _ensure_name_free(groups: list[CategoryGroup], name: str, except_id: int | None = None) -> None:
    if any(group_key(g.name) == group_key(name) and g.id != except_id for g in groups):
        raise ConflictError(tr("errors.category_group_exists"), code="category_group_already_exists", context={"name": name})


def list_groups(db: Session) -> list[CategoryGroup]:
    return display_order(repo.list_all(db))


def _next_position(groups: Iterable[CategoryGroup]) -> int:
    """À la fin si un ordre est choisi, sinon 0 comme les autres (tri par total)."""
    last = max((g.position for g in groups), default=0)
    return last + 1 if last else 0


def create_group(db: Session, payload: CategoryGroupCreate) -> CategoryGroup:
    groups = repo.list_all(db)
    _ensure_name_free(groups, payload.name)
    group = CategoryGroup(name=payload.name, color=payload.color, position=_next_position(groups))
    repo.add(db, group)
    db.commit()
    db.refresh(group)
    return group


def update_group(db: Session, group_id: int, payload: CategoryGroupUpdate) -> CategoryGroup:
    group = require_group(db, group_id)
    changes = payload.model_dump(exclude_unset=True)
    groups = repo.list_all(db)
    if "name" in changes:
        _ensure_name_free(groups, changes["name"], except_id=group.id)
        group.name = changes["name"]
    if "color" in changes:
        group.color = changes["color"]
    if "position" in changes:
        for rank, other in enumerate(moved(groups, group, changes["position"]), 1):
            other.position = rank
    db.commit()
    db.refresh(group)
    return group


def delete_group(db: Session, group_id: int) -> None:
    repo.delete(db, require_group(db, group_id))
    db.commit()


def ensure_groups(db: Session, names: Iterable[str | None]) -> dict[str | None, CategoryGroup | None]:
    """Groupe de chaque nom, retrouvé sans tenir compte de la casse ou créé. Ne commite pas."""
    groups = repo.list_all(db)
    by_key = {group_key(g.name): g for g in groups}
    found: dict[str | None, CategoryGroup | None] = {None: None}
    for name in names:
        if name is None or name in found:
            continue
        if group_key(name) not in by_key:
            by_key[group_key(name)] = CategoryGroup(name=name, position=_next_position(by_key.values()))
            repo.add(db, by_key[group_key(name)])
        found[name] = by_key[group_key(name)]
    return found
