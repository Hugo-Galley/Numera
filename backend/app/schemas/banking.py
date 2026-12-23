"""Connexion bancaire Enable Banking : réglages, banques, sessions de consentement et liens de comptes.

Ni la clé privée ni l'IBAN complet ne sont jamais renvoyés (seulement `has_private_key` et `iban_hint`)."""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class BankingSettingsRead(BaseModel):
    app_id: str | None
    has_private_key: bool
    redirect_url: str  # `{notify.public_url}/banking/callback`, vide sans adresse publique
    configured: bool


class BankingSettingsUpdate(BaseModel):
    app_id: str = Field(min_length=1, max_length=64)
    private_key: str | None = Field(default=None, max_length=10_000)  # absente : la clé enregistrée est gardée
    current_password: str | None = Field(default=None, max_length=256)  # obligatoire (400 sinon)


class AspspRead(BaseModel):
    name: str
    country: str
    logo: str | None = None
    maximum_consent_validity: int | None = None  # secondes


class BankAuthorizeRequest(BaseModel):
    aspsp_name: str = Field(min_length=1, max_length=120)
    country: str = Field(pattern=r"^[A-Z]{2}$")
    renew_session_id: int | None = None


class BankAuthorizeResponse(BaseModel):
    url: str


class BankSessionCreate(BaseModel):
    code: str = Field(min_length=1, max_length=1024)
    state: str = Field(min_length=1, max_length=128)


class BankAccountRead(BaseModel):
    uid: str
    name: str
    iban_hint: str
    currency: str
    linked_account_id: int | None


class BankSessionRead(BaseModel):
    id: int
    aspsp_name: str
    country: str
    valid_until: datetime | None
    status: Literal["active", "expired", "revoked", "pending"]
    accounts: list[BankAccountRead]


class BankLinkUpdate(BaseModel):
    session_id: int
    account_uid: str = Field(min_length=1, max_length=64)


class BankLinkRead(BaseModel):
    account_id: int
    session_id: int
    account_uid: str
    aspsp_name: str
    iban_hint: str
    valid_until: datetime | None
    last_sync_at: datetime | None
    last_error: str | None
    last_imported: int
    last_merged: int = 0  # opérations bancaires rapprochées d'une saisie à la dernière synchro
    bank_balance: float | None
    balance_gap: float | None  # solde banque − solde Numera ; None s'ils concordent (à 0,01 près) ou sans solde
