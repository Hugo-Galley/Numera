from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.time import utcnow_naive
from app.db.base import Base


class BankSession(Base):
    """Consentement DSP2 donné à une banque via Enable Banking (ni identifiant ni secret bancaire n'est stocké).

    `pending` tant que l'utilisateur n'est pas revenu de sa banque (`state` aléatoire, effacé à l'usage), puis
    `active` jusqu'à `valid_until` ; `expired` / `revoked` quand la banque ou le temps y met fin. `accounts_json`
    garde les comptes que la banque a partagés (uid, nom, IBAN, empreinte, devise)."""

    __tablename__ = "bank_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    aspsp_name: Mapped[str] = mapped_column(String(120), nullable=False)
    country: Mapped[str] = mapped_column(String(2), nullable=False)
    state: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    session_id: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="pending", nullable=False)
    valid_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    accounts_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    # Renouvellement : session dont les liens passeront sur celle-ci une fois le consentement donné
    renew_session_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    expiry_warned_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    expired_notified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)


class BankLink(Base):
    """Compte bancaire d'une session rattaché à un compte Numera (`courant` ou `epargne`), un pour un.

    `last_sync_at` : dernière tentative (échéance de 8 h) ; `synced_until` : dernière synchro réussie (fenêtre de
    lecture des passages suivants) ; `balance_gap` : solde banque − solde Numera après la synchro, None s'ils
    concordent ou si la banque n'a pas donné de solde."""

    __tablename__ = "bank_links"

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), unique=True, nullable=False)
    session_id: Mapped[int] = mapped_column(ForeignKey("bank_sessions.id", ondelete="CASCADE"), index=True,
                                            nullable=False)
    account_uid: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    synced_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_imported: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    last_merged: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    bank_balance: Mapped[float | None] = mapped_column(Float, nullable=True)
    balance_gap: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)


class DeletedBankOperation(Base):
    """Référence d'une opération de la synchro bancaire que l'utilisateur a supprimée : elle ne revient plus."""

    __tablename__ = "deleted_bank_operations"
    __table_args__ = (UniqueConstraint("account_id", "external_ref", name="uq_deleted_bank_operations_ref"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), nullable=False)
    external_ref: Mapped[str] = mapped_column(String(128), nullable=False)
    deleted_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)
