from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.category import Category


class CategorizationRule(Base):
    __tablename__ = "categorization_rules"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    pattern: Mapped[str] = mapped_column(String(255), nullable=False) # Case-insensitive match on merchant or note
    category_id: Mapped[int | None] = mapped_column(ForeignKey("categories.id", ondelete="SET NULL"), nullable=True, index=True)
    direction: Mapped[str | None] = mapped_column(String(16), nullable=True)  # Entree, Sortie ; NULL = les deux
    transaction_type: Mapped[str | None] = mapped_column(String(32), nullable=True) # Type donné à la ligne (Entree, Sortie…) ; NULL = inchangé
    merchant_name: Mapped[str | None] = mapped_column(String(120), nullable=True) # Normalized merchant name
    priority: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    category: Mapped["Category"] = relationship("Category")
