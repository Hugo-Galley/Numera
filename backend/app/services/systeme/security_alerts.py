"""Alerte de sécurité poussée sur les canaux de notification activés (ntfy / Telegram).

Envoyée hors de la requête (thread) : une connexion refusée ne doit pas attendre un serveur ntfy
lent. Aucun canal activé : rien n'est envoyé. Le texte suit la langue des notifications.
"""
import asyncio
import threading
from typing import Any

from sqlalchemy.orm import Session

from app.core.i18n import set_language, tr
from app.core.logging import get_logger
from app.integrations.notifications import Channel, send_all
from app.services.systeme.notifications import enabled_channels, load_settings

logger = get_logger(__name__)


def _send(channels: list[Channel], language: str, key: str, variables: dict[str, Any]) -> None:
    set_language(language)  # thread neuf : pas d'en-tête Accept-Language
    try:
        asyncio.run(send_all(channels, tr(f"{key}.title"), tr(f"{key}.body", **variables), priority="high"))
    except Exception:
        logger.exception("Security alert %s could not be sent", key)


def notify_security_event(db: Session, key: str, **variables: Any) -> None:
    """Pousse l'alerte `key` (clés `<key>.title` et `<key>.body` des catalogues) sans bloquer l'appelant."""
    channels = enabled_channels(db)
    if not channels:
        return
    language = load_settings(db).language
    threading.Thread(target=_send, args=(channels, language, key, variables), daemon=True).start()
