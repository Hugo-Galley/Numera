from sqlalchemy import Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class CategoryGroup(Base):
    """Groupe de catégories, affiché comme un nœud du Sankey."""

    __tablename__ = "category_groups"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    color: Mapped[str | None] = mapped_column(String(20), nullable=True)
    # Ordre choisi ; tous à 0 tant que personne ne les a déplacés (tri par total dans le Sankey)
    position: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
