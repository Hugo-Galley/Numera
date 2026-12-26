from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.time import utcnow_naive
from app.db.base import Base


class RecurringDecision(Base):
    """Réponse de l'utilisateur : ce libellé bancaire est (`accepted`) ou n'est pas cette récurrence.

    `label_key` : partie stable du libellé (`domain/expected.py::label_key`). Un refus ne vaut que pour un montant
    voisin de `amount` (le 13e mois et la paie portent le même libellé)."""

    __tablename__ = "recurring_decisions"

    id: Mapped[int] = mapped_column(primary_key=True)
    recurring_transaction_id: Mapped[int] = mapped_column(
        ForeignKey("recurring_transactions.id", ondelete="CASCADE"), index=True, nullable=False)
    label_key: Mapped[str] = mapped_column(String(255), nullable=False)
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    accepted: Mapped[bool] = mapped_column(Boolean, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)
