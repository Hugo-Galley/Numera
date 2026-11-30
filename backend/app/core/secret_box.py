"""Chiffrement au repos des secrets rangés dans `system_settings` (secret TOTP, jetons ntfy / Telegram).

Fernet (AES-128-CBC + HMAC-SHA256) avec une clé dérivée de `SECRET_KEY` par HKDF-SHA256 : une copie de
la base seule (sauvegarde égarée, fichier .db copié) ne livre plus ces secrets. Une valeur chiffrée
commence par `ENCRYPTED_PREFIX` ; une valeur sans ce préfixe est une ancienne valeur en clair, lue
telle quelle (la migration `b7e2d4f9a1c3` les chiffre). Changer `SECRET_KEY` rend ces valeurs
illisibles : elles sont alors lues vides (TOTP à reconfigurer avec un code de secours, jetons à
ressaisir), jamais une exception.
"""
import base64
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

ENCRYPTED_PREFIX = "enc:v1:"
_HKDF_INFO = b"numera/system-settings/v1"


@lru_cache(maxsize=4)
def _fernet(secret_key: str) -> Fernet:
    key = HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=_HKDF_INFO).derive(secret_key.encode("utf-8"))
    return Fernet(base64.urlsafe_b64encode(key))


def is_encrypted(value: str | None) -> bool:
    return bool(value) and str(value).startswith(ENCRYPTED_PREFIX)


def encrypt_secret(value: str) -> str:
    """Valeur chiffrée à stocker ; une chaîne vide reste vide (secret effacé)."""
    if not value:
        return ""
    token = _fernet(settings.SECRET_KEY).encrypt(value.encode("utf-8")).decode("ascii")
    return ENCRYPTED_PREFIX + token


def decrypt_secret(stored: str | None) -> str:
    """Valeur en clair ; une ancienne valeur non chiffrée est rendue telle quelle, une valeur illisible vide."""
    if not stored:
        return ""
    if not stored.startswith(ENCRYPTED_PREFIX):
        return stored
    try:
        return _fernet(settings.SECRET_KEY).decrypt(stored[len(ENCRYPTED_PREFIX):].encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError):
        logger.error("A stored secret cannot be decrypted (SECRET_KEY changed?): read as empty")
        return ""
