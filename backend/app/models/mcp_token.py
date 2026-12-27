from datetime import datetime

from sqlalchemy import Boolean, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.time import utcnow_naive
from app.db.base import Base


class McpToken(Base):
    """Token d'accès au serveur MCP, généré depuis l'interface. Seule son empreinte SHA-256 est stockée."""

    __tablename__ = "mcp_tokens"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    token_prefix: Mapped[str] = mapped_column(String(16), nullable=False)  # affichage : « nmr_ab12… »
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Au-delà, le jeton est refusé (401) ; NULL : sans échéance, seulement si demandé à la création
    expires_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # Droit de modifier les données par `/agent-edits/` (choisi à la création, jamais changé ensuite)
    can_write: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0", nullable=False)
