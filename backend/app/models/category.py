from sqlalchemy import Boolean, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.category_group import CategoryGroup


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    icon: Mapped[str | None] = mapped_column(String(50), nullable=True)
    color: Mapped[str | None] = mapped_column(String(20), nullable=True)
    type: Mapped[str] = mapped_column(String(32), nullable=False)
    # Sens de la catégorie dans les calculs (`domain/category_roles.py`) ; NULL = catégorie normale
    role: Mapped[str | None] = mapped_column(String(20), nullable=True)
    monthly_limit: Mapped[float | None] = mapped_column(nullable=True)
    annual_limit: Mapped[float | None] = mapped_column(nullable=True)
    group_id: Mapped[int | None] = mapped_column(
        ForeignKey("category_groups.id", ondelete="SET NULL", name="fk_categories_group_id_category_groups"), index=True, nullable=True)
    # Archivée : masquée des sélecteurs, historique et analytics inchangés
    archived: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0", nullable=False)

    category_group: Mapped[CategoryGroup | None] = relationship(lazy="selectin", passive_deletes=True)

    @property
    def group(self) -> str | None:
        """Nom du groupe, en lecture seule."""
        return self.category_group.name if self.category_group else None
