from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.time import utcnow_naive
from app.db.base import Base


class AgentEdit(Base):
    """Une action d'écriture faite par un agent avec un token MCP autorisé (journal, `services/systeme/agent_edits/`)."""

    __tablename__ = "agent_edits"

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, index=True, nullable=False)
    # Pas de clé étrangère : le journal survit à la révocation du token
    token_id: Mapped[int] = mapped_column(Integer, nullable=False)
    token_name: Mapped[str] = mapped_column(String(100), nullable=False)
    action: Mapped[str] = mapped_column(String(40), nullable=False)
    subject: Mapped[str | None] = mapped_column(String(255), nullable=True)
    touched_transactions: Mapped[int] = mapped_column(Integer, nullable=False)
    undone_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    restored_rows: Mapped[int | None] = mapped_column(Integer, nullable=True)
    skipped_rows: Mapped[int | None] = mapped_column(Integer, nullable=True)

    changes: Mapped[list["AgentEditChange"]] = relationship(
        "AgentEditChange", cascade="all, delete-orphan", passive_deletes=True, order_by="AgentEditChange.id")


class AgentEditChange(Base):
    """Valeurs d'une ligne avant et après l'action (champs changés seulement ; `before` nul : ligne créée)."""

    __tablename__ = "agent_edit_changes"

    id: Mapped[int] = mapped_column(primary_key=True)
    edit_id: Mapped[int] = mapped_column(ForeignKey("agent_edits.id", ondelete="CASCADE"), index=True, nullable=False)
    entity: Mapped[str] = mapped_column(String(40), nullable=False)  # nom de table
    row_id: Mapped[int] = mapped_column(Integer, nullable=False)
    label: Mapped[str | None] = mapped_column(String(255), nullable=True)
    row_date: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    currency: Mapped[str | None] = mapped_column(String(3), nullable=True)  # devise du compte
    before: Mapped[dict[str, Any] | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    after: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
