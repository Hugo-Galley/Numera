"""system_settings : chiffre au repos le secret TOTP et les jetons ntfy / Telegram

Les valeurs déjà chiffrées (préfixe `enc:v1:`) et les valeurs vides sont laissées telles quelles :
la migration se rejoue sans effet. Le downgrade remet les valeurs en clair.

Revision ID: b7e2d4f9a1c3
Revises: a3f8c1d6e9b2
Create Date: 2026-11-29 11:00:00.000000

"""
from collections.abc import Callable, Sequence

import sqlalchemy as sa

from alembic import op
from app.core.secret_box import ENCRYPTED_PREFIX, decrypt_secret, encrypt_secret

revision: str = "b7e2d4f9a1c3"
down_revision: str | Sequence[str] | None = "a3f8c1d6e9b2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SECRET_KEYS = ("totp_secret", "totp_pending_secret", "notify.ntfy.token", "notify.telegram.bot_token")


def _rewrite(transform: Callable[[str], str], select_encrypted: bool) -> None:
    bind = op.get_bind()
    rows = bind.execute(
        sa.text("SELECT key, value FROM system_settings WHERE key IN :keys").bindparams(
            sa.bindparam("keys", expanding=True)
        ),
        {"keys": list(SECRET_KEYS)},
    ).fetchall()
    for key, value in rows:
        if value and value.startswith(ENCRYPTED_PREFIX) == select_encrypted:
            bind.execute(
                sa.text("UPDATE system_settings SET value = :value WHERE key = :key"),
                {"value": transform(value), "key": key},
            )


def upgrade() -> None:
    _rewrite(encrypt_secret, select_encrypted=False)


def downgrade() -> None:
    _rewrite(decrypt_secret, select_encrypted=True)
