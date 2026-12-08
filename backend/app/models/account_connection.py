from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.time import utcnow_naive
from app.db.base import Base


class AccountConnection(Base):
    """Synchronisation automatique d'un compte valorisé (xpub Bitcoin, clé Coinbase en lecture seule).

    `secret` est chiffré au repos (`core/secret_box.py`) ; `hint` en montre le début et la fin pour l'affichage."""

    __tablename__ = "account_connections"

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), unique=True, nullable=False)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    secret: Mapped[str] = mapped_column(Text, nullable=False)
    hint: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Bitcoin : état du dernier parcours (types d'adresse, derniers index utilisés, date du parcours complet), JSON
    scan_state: Mapped[str | None] = mapped_column(Text, nullable=True)
