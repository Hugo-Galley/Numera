"""TOTP (RFC 6238 : SHA-1, 6 chiffres, pas de 30 s), compatible Google Authenticator et équivalents.

Implémenté avec la bibliothèque standard ; seul le QR code passe par `segno`.
"""
import base64
import hashlib
import hmac
import json
import secrets
import struct
import time
from datetime import timedelta
from urllib.parse import quote, urlencode

import jwt
import segno
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logging import get_logger
from app.core.time import utcnow_aware
from app.db.system_settings import get_secret_setting, get_setting, set_setting

logger = get_logger(__name__)

PERIOD = 30
DIGITS = 6
# Tolérance d'un pas de part et d'autre (horloge du téléphone légèrement décalée)
VALID_WINDOW = 1
ISSUER = "Numera"
SECRET_KEY_SETTING = "totp_secret"
LAST_STEP_SETTING = "totp_last_step"
RECOVERY_SETTING = "totp_recovery_codes"
MFA_TOKEN_TTL_SECONDS = 300


def generate_secret() -> str:
    """Secret base32 de 160 bits (taille recommandée par la RFC 4226)."""
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def _code_at(secret: str, step: int) -> str:
    key = base64.b32decode(secret + "=" * (-len(secret) % 8), casefold=True)
    digest = hmac.new(key, struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(value % 10**DIGITS).zfill(DIGITS)


def current_step(now: float | None = None) -> int:
    return int((time.time() if now is None else now) // PERIOD)


def code_for(secret: str, now: float | None = None) -> str:
    return _code_at(secret, current_step(now))


def verify(secret: str, code: str, last_step: int = -1, now: float | None = None) -> int | None:
    """Pas de temps du code s'il est valide et postérieur à `last_step` (un code déjà utilisé est
    refusé, même encore dans sa fenêtre de validité), sinon None."""
    code = "".join(code.split())
    if len(code) != DIGITS or not code.isdigit():
        return None
    step = current_step(now)
    for candidate in range(step - VALID_WINDOW, step + VALID_WINDOW + 1):
        if candidate > last_step and hmac.compare_digest(_code_at(secret, candidate), code):
            return candidate
    return None


def provisioning_uri(secret: str, account: str) -> str:
    label = quote(f"{ISSUER}:{account}", safe=":@")
    query = urlencode({"secret": secret, "issuer": ISSUER, "algorithm": "SHA1", "digits": DIGITS, "period": PERIOD})
    return f"otpauth://totp/{label}?{query}"


def qr_svg_data_uri(uri: str) -> str:
    return segno.make(uri, error="m").svg_data_uri(scale=5, border=2)


def generate_recovery_codes(count: int = 10) -> list[str]:
    """Codes de secours à usage unique, format `xxxxx-xxxxx` (base32 minuscule, sans ambiguïté 0/O)."""
    alphabet = "abcdefghjkmnpqrstuvwxyz23456789"
    codes = []
    for _ in range(count):
        raw = "".join(secrets.choice(alphabet) for _ in range(10))
        codes.append(f"{raw[:5]}-{raw[5:]}")
    return codes


def hash_recovery_code(code: str) -> str:
    return hashlib.sha256(normalize_recovery_code(code).encode()).hexdigest()


def normalize_recovery_code(code: str) -> str:
    return "".join(ch for ch in code.lower() if ch.isalnum())


def is_enabled(db: Session) -> bool:
    return bool(get_secret_setting(db, SECRET_KEY_SETTING))


def create_mfa_token(username: str) -> str:
    now = utcnow_aware()
    return jwt.encode(
        {"purpose": "totp", "u": username, "iat": now, "exp": now + timedelta(seconds=MFA_TOKEN_TTL_SECONDS)},
        settings.SECRET_KEY,
        algorithm=settings.ALGORITHM,
    )


def recovery_hashes(db: Session) -> list[str]:
    try:
        data = json.loads(get_setting(db, RECOVERY_SETTING, "[]"))
    except (TypeError, ValueError):
        return []
    return data if isinstance(data, list) else []


def check_second_factor(db: Session, code: str) -> bool:
    """Code TOTP (jamais deux fois le même) ou code de secours (consommé)."""
    secret = get_secret_setting(db, SECRET_KEY_SETTING)
    if not secret:
        return False
    step = verify(secret, code, int(get_setting(db, LAST_STEP_SETTING, "-1") or -1))
    if step is not None:
        set_setting(db, LAST_STEP_SETTING, str(step))
        return True
    if not normalize_recovery_code(code):
        return False
    hashed = hash_recovery_code(code)
    hashes = recovery_hashes(db)
    if hashed in hashes:
        hashes.remove(hashed)
        set_setting(db, RECOVERY_SETTING, json.dumps(hashes))
        logger.info("Recovery code used, %d left", len(hashes))
        return True
    return False
