"""Réglages de la connexion bancaire : identifiant d'application Enable Banking et clé privée (chiffrée au repos).

L'adresse de retour du consentement dérive de l'adresse publique déjà saisie pour les notifications
(`notify.public_url`) : sans elle, la banque ne saurait où renvoyer l'utilisateur."""
import asyncio
from collections.abc import Awaitable, Callable

import httpx
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import BusinessRuleError, DomainError, ExternalServiceError
from app.core.i18n import tr
from app.core.logging import get_logger
from app.db.system_settings import get_secret_setting, get_setting, set_secret_setting, set_setting
from app.integrations.enable_banking import (
    REDIRECT_REFUSED,
    EnableBankingClient,
    EnableBankingError,
    validate_private_key,
)
from app.schemas.banking import BankingSettingsRead, BankingSettingsUpdate
from app.services.systeme.admin import require_current_password
from app.services.systeme.notifications import load_settings as load_notification_settings

logger = get_logger(__name__)

APP_ID_KEY = "banking.app_id"
PRIVATE_KEY_KEY = "banking.private_key"
CALLBACK_PATH = "/banking/callback"

# Remplacés en test (httpx.MockTransport, attente nulle) ; None : vrai réseau
TRANSPORT: httpx.AsyncBaseTransport | None = None
SLEEP: Callable[[float], Awaitable[None]] = asyncio.sleep


def redirect_url(db: Session) -> str:
    public_url = load_notification_settings(db).public_url.strip().rstrip("/")
    return f"{public_url}{CALLBACK_PATH}" if public_url else ""


def get_settings(db: Session) -> BankingSettingsRead:
    app_id = str(get_setting(db, APP_ID_KEY) or "") or None
    has_key = bool(get_secret_setting(db, PRIVATE_KEY_KEY))
    redirect = redirect_url(db)
    return BankingSettingsRead(app_id=app_id, has_private_key=has_key, redirect_url=redirect,
                               configured=bool(app_id and has_key and redirect))


def refusal(db: Session, exc: EnableBankingError) -> DomainError:
    """Erreur montrée à l'utilisateur : ce qu'il peut corriger (clé, adresse de retour) n'est pas une panne."""
    if exc.credentials_refused:
        return BusinessRuleError(tr("errors.banking_credentials_refused"))
    if exc.code == REDIRECT_REFUSED:
        return BusinessRuleError(tr("errors.banking_redirect_refused", url=redirect_url(db)))
    return ExternalServiceError(tr("errors.banking_unavailable"))


async def _check_credentials(db: Session, app_id: str, private_key: str) -> None:
    """Refuse un identifiant et une clé qui ne vont pas ensemble ; Enable Banking en panne n'empêche pas d'enregistrer."""
    try:
        async with EnableBankingClient(app_id, private_key, transport=TRANSPORT, sleep=SLEEP) as client:
            await client.aspsps("FR")
    except EnableBankingError as exc:
        logger.warning("Enable Banking : vérification des identifiants en échec (%s)", exc)
        if exc.credentials_refused:
            raise refusal(db, exc) from exc


async def update_settings(db: Session, payload: BankingSettingsUpdate) -> BankingSettingsRead:
    """Mot de passe exigé : la clé donne accès aux relevés bancaires (un jeton de session volé ne suffit pas)."""
    require_current_password(db, payload.current_password)
    private_key = (payload.private_key or "").strip()
    if private_key:
        try:
            validate_private_key(private_key)
        except ValueError as exc:
            raise BusinessRuleError(tr("errors.banking_invalid_key")) from exc
    app_id = payload.app_id.strip()
    used_key = private_key or get_secret_setting(db, PRIVATE_KEY_KEY)
    if app_id and used_key:
        await _check_credentials(db, app_id, used_key)  # réseau : avant toute écriture
    if private_key:
        set_secret_setting(db, PRIVATE_KEY_KEY, private_key)
    set_setting(db, APP_ID_KEY, app_id)
    db.commit()
    return get_settings(db)


def cache_scope(db: Session) -> str:
    """Clé de cache des lectures publiques (liste des banques) : application et serveur visés."""
    return f"{get_setting(db, APP_ID_KEY) or ''}@{settings.ENABLE_BANKING_API_URL}"


def open_client(db: Session) -> EnableBankingClient:
    """Client authentifié ; `BusinessRuleError` si l'identifiant ou la clé manquent (ou si la clé est illisible)."""
    app_id = str(get_setting(db, APP_ID_KEY) or "").strip()
    private_key = get_secret_setting(db, PRIVATE_KEY_KEY)
    if not app_id or not private_key:
        raise BusinessRuleError(tr("errors.banking_not_configured"))
    try:
        return EnableBankingClient(app_id, private_key, transport=TRANSPORT, sleep=SLEEP)
    except ValueError as exc:
        raise BusinessRuleError(tr("errors.banking_invalid_key")) from exc
