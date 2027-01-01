from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.core.i18n import tr
from app.models.merchant import Merchant
from app.repositories.budget import merchants as repo


def _require(db: Session, merchant_id: int) -> Merchant:
    merchant = repo.get(db, merchant_id)
    if not merchant:
        raise NotFoundError(tr("errors.merchant_not_found"))
    return merchant


def get_merchants(db: Session, skip: int, limit: int, search: str | None) -> list[Merchant]:
    return repo.list_page(db, skip, limit, search)


def get_or_create_by_name(db: Session, name: str) -> Merchant:
    """Marchand canonique de ce nom, créé au besoin (sans commit : l'appelant valide)."""
    merchant = repo.get_by_name(db, name)
    if not merchant:
        merchant = Merchant(name=name)
        repo.add(db, merchant)
    return merchant


def rename_if_free(db: Session, old: str, new: str) -> None:
    """Renomme un marchand si le nouveau nom n'est pas déjà pris (sans commit : l'appelant valide)."""
    merchant = repo.get_by_name(db, old)
    if merchant and not repo.name_taken(db, new):
        merchant.name = new


def get_merchant(db: Session, merchant_id: int) -> Merchant:
    return _require(db, merchant_id)


def get_unnormalized_merchant_labels(db: Session, min_count: int) -> list[dict[str, Any]]:
    """Libellés bancaires fréquents encore rattachés à aucun marchand."""
    return [{"label": r.merchant, "count": r.count} for r in repo.unnormalized_labels(db, min_count)]
