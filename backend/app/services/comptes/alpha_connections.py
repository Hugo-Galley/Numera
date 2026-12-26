"""Connexions automatiques (banque, Bitcoin, Coinbase) : version alpha, désactivées par défaut.

Tant que le réglage est éteint, aucune connexion ni synchronisation ne part, y compris en tâche de fond. Les
connexions déjà enregistrées sont conservées (en pause) et restent supprimables."""
from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleError
from app.core.i18n import tr
from app.db.system_settings import get_setting, set_setting

SETTING_KEY = "connections.alpha_enabled"


def is_enabled(db: Session) -> bool:
    return str(get_setting(db, SETTING_KEY, "false")) == "true"


def set_enabled(db: Session, enabled: bool) -> bool:
    set_setting(db, SETTING_KEY, "true" if enabled else "false")
    db.commit()
    return enabled


def require_enabled(db: Session) -> None:
    if not is_enabled(db):
        raise BusinessRuleError(tr("errors.alpha_connections_disabled"), code="alpha_connections_disabled")
