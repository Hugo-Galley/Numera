from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class BalanceSnapshot(Base):
    __tablename__ = "balance_snapshots"
    # Un seul point zéro par compte (règle métier n° 5), garanti par la base : index unique partiel
    __table_args__ = (
        Index("uq_balance_snapshots_zero_point", "account_id", unique=True,
              sqlite_where=text("is_zero_point = 1"), postgresql_where=text("is_zero_point")),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), index=True)
    date: Mapped[datetime] = mapped_column(DateTime, index=True)
    current_value: Mapped[float] = mapped_column(Float, nullable=False)
    note: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_zero_point: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
