from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, Float, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.time import utcnow_naive
from app.db.base import Base


class Account(Base):
    __tablename__ = "accounts"
    __allow_unmapped__ = True  # `balance` n'est pas une colonne

    # Solde calculé à la lecture (jamais persisté) : posé par les services avant la sérialisation.
    balance: float = 0.0
    third_party_balance: float = 0.0  # part du solde détenue pour des tiers (positions attribuées)

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    type: Mapped[str] = mapped_column(String(32), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="EUR")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    color: Mapped[str | None] = mapped_column(String(20), nullable=True)

    # Asset Allocation (Sprint 4)
    asset_class: Mapped[str | None] = mapped_column(String(32), nullable=True)
    sector: Mapped[str | None] = mapped_column(String(64), nullable=True)
    geographic_zone: Mapped[str | None] = mapped_column(String(64), nullable=True)

    # Institution / Bank (e.g. BRED, SG, Boursorama...)
    institution: Mapped[str | None] = mapped_column(String(64), nullable=True)
    logo: Mapped[str | None] = mapped_column(String(64), nullable=True)  # "si:<slug>" (Simple Icons) ou "file:<hash>.png" (favicon local)

    # Assurance Vie split
    fonds_euros_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    fonds_investis_pct: Mapped[float | None] = mapped_column(Float, nullable=True)

    # "positions" : valeur = positions × cours + espèces (PEA, CTO) ; "snapshot" : dernier relevé saisi (crypto, etc.)
    valuation_mode: Mapped[str] = mapped_column(String(12), default="positions", server_default="positions", nullable=False)

    # Enveloppe fiscale française (pea, per, cto, assurance_vie, livret_a) et date d'ouverture : page Fiscalité
    tax_wrapper: Mapped[str | None] = mapped_column(String(16), nullable=True)
    opened_at: Mapped[date | None] = mapped_column(Date, nullable=True)

    # Compte tenu pour le compte d'un tiers (nom du tiers) : consultable, mais hors de tous les totaux personnels
    held_for: Mapped[str | None] = mapped_column(String(60), nullable=True)

    is_main: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0", nullable=False)

    # Solde validé explicitement (« Rien n'a bougé », rapprochement sans écart, solde lu à la source) : revue de mois
    last_verified_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow_naive, nullable=False)
    # Dernière saisie, import ou validation : rappel du bandeau du tableau de bord (`services/comptes/activity.py`)
    last_activity_at: Mapped[datetime] = mapped_column(
        DateTime, default=utcnow_naive, server_default="1970-01-01 00:00:00", nullable=False)

    # Date de l'inventaire « Point Zéro » des positions : les opérations sur titres antérieures
    # sont couvertes par l'inventaire et ignorées par `rebuild_holdings`.
    holdings_baseline_date: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
