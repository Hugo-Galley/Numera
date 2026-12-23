from datetime import timedelta
from typing import Any

import bcrypt
import jwt

from app.core.config import settings
from app.core.time import utcnow_aware

# bcrypt ne lit que 72 octets et refuse un mot de passe plus long (même limite dans scripts/ops/change_password.py)
MAX_PASSWORD_BYTES = 72


def create_access_token(
    subject: str | Any, expires_delta: timedelta | None = None, auth_time: int | None = None
) -> str:
    """JWT de session. `auth_time` (horodatage Unix de la connexion par mot de passe) est conservé
    d'un renouvellement à l'autre pour borner la durée totale d'une session."""
    now = utcnow_aware()
    expire = now + expires_delta if expires_delta else now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode = {"exp": expire, "sub": str(subject), "auth_time": auth_time or int(now.timestamp())}
    return jwt.encode(
        to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM
    )


def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"), hashed_password.encode("utf-8")
        )
    except ValueError:  # hash mal formé (bcrypt lève ValueError) : mot de passe refusé
        return False


def is_password_too_long(password: str) -> bool:
    return len(password.encode("utf-8")) > MAX_PASSWORD_BYTES


def get_password_hash(password: str) -> str:
    return bcrypt.hashpw(
        password.encode("utf-8"), bcrypt.gensalt()
    ).decode("utf-8")
