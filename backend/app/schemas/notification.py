from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.core.i18n import tr
from app.core.url_safety import is_static_destination_allowed

Severity = Literal["low", "medium", "high"]


class NotificationSettingsRead(BaseModel):
    """Réglages des notifications ; les jetons sont masqués (`••••` + 4 derniers caractères)."""
    ntfy_enabled: bool
    ntfy_server: str
    ntfy_topic: str
    ntfy_token: str
    telegram_enabled: bool
    telegram_bot_token: str
    telegram_chat_id: str
    min_severity: Severity
    weekly_digest: bool
    hide_amounts: bool
    public_url: str
    language: Literal["fr", "en", "es"]


class NotificationSettingsUpdate(BaseModel):
    ntfy_enabled: bool | None = None
    ntfy_server: str | None = Field(default=None, max_length=200)
    ntfy_topic: str | None = Field(default=None, max_length=120)
    ntfy_token: str | None = Field(default=None, max_length=200)
    telegram_enabled: bool | None = None
    telegram_bot_token: str | None = Field(default=None, max_length=200)
    telegram_chat_id: str | None = Field(default=None, max_length=64)
    min_severity: Severity | None = None
    weekly_digest: bool | None = None
    hide_amounts: bool | None = None
    public_url: str | None = Field(default=None, max_length=300)
    # Langue des messages envoyés par la tâche de fond (sans requête HTTP, donc sans Accept-Language) ; pas sensible
    language: Literal["fr", "en", "es"] | None = None
    # Exigé quand une destination d'envoi ou le masquage des montants change (jeton de session volé)
    current_password: str | None = None

    @field_validator("ntfy_server", "public_url")
    @classmethod
    def _http_url(cls, value: str | None) -> str | None:
        if value and not value.strip().lower().startswith(("http://", "https://")):
            raise ValueError(tr("validation.url_scheme"))
        return value

    @field_validator("ntfy_server")
    @classmethod
    def _public_destination(cls, value: str | None) -> str | None:
        """Le backend envoie des requêtes à ce serveur : jamais vers le réseau interne (SSRF)."""
        if value and not is_static_destination_allowed(value):
            raise ValueError(tr("validation.url_not_public"))
        return value


class NotificationTestRequest(BaseModel):
    channel: Literal["ntfy", "telegram"]


class NotificationTestResult(BaseModel):
    channel: str
    delivered: bool
