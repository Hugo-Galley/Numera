"""Plafond global des échecs de connexion, partagé par le mot de passe, le code TOTP et la passkey."""
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import RateLimitedError
from app.core.i18n import tr
from app.core.logging import get_logger
from app.core.login_rate_limit import GLOBAL_KEY, global_failure_limiter
from app.core.request_info import RequestInfo
from app.services.systeme.login_events import record_login
from app.services.systeme.security_alerts import notify_security_event

logger = get_logger(__name__)


def ensure_global_allowed(db: Session, request: RequestInfo, method: str) -> None:
    """429 pendant le blocage global (déclenché par `LOGIN_GLOBAL_MAX_FAILURES` échecs en une heure)."""
    if not global_failure_limiter.is_allowed(GLOBAL_KEY):
        record_login(db, request, method, False, "rate_limited")
        raise RateLimitedError(tr("errors.too_many_attempts"), settings.LOGIN_LOCKOUT_SECONDS)


def record_global_failure(db: Session) -> None:
    """Compte un échec ; au déclenchement du blocage, journalise et prévient sur ntfy / Telegram."""
    if global_failure_limiter.record_failure(GLOBAL_KEY):
        logger.warning("Global login lockout: too many failed attempts across all clients")
        notify_security_event(db, "security.global_lockout", minutes=settings.LOGIN_LOCKOUT_SECONDS // 60)
