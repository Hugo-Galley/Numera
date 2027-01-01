from typing import TYPE_CHECKING

from sqlalchemy import JSON, Boolean, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.category import Category


class CategorizationRule(Base):
    __tablename__ = "categorization_rules"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    # Textes cherchés dans le libellé ou la note, sans tenir compte des majuscules : un seul suffit
    patterns: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    # Remboursement : la catégorie vient du sens de l'opération (`domain/categorization.py::rule_category`), jamais de la règle
    is_reimbursement: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0", nullable=False)
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id", ondelete="SET NULL"), nullable=True, index=True)
    direction: Mapped[str | None] = mapped_column(String(16), nullable=True)  # Entree, Sortie ; NULL = les deux
    transaction_type: Mapped[str | None] = mapped_column(String(32), nullable=True) # Type donné à la ligne (Entree, Sortie…) ; NULL = inchangé
    merchant_name: Mapped[str | None] = mapped_column(String(120), nullable=True) # Nom affiché, donné via `merchants`
    priority: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    category: Mapped["Category"] = relationship("Category")
