"""Secrets stockés dans system_settings (secret TOTP, jetons ntfy et Telegram) : chiffrés au repos."""
import time

from app.core import totp as core_totp
from app.core.secret_box import ENCRYPTED_PREFIX, decrypt_secret, encrypt_secret
from app.db.system_settings import get_secret_setting, get_setting, set_setting
from app.models.system_setting import SystemSetting
from app.services.systeme import notifications


def _raw(db, key: str) -> str | None:
    row = db.query(SystemSetting).filter(SystemSetting.key == key).first()
    return row.value if row else None


def test_encrypt_roundtrip_and_plain_legacy_values_are_read_as_is():
    stored = encrypt_secret("JBSWY3DPEHPK3PXP")
    assert stored.startswith(ENCRYPTED_PREFIX)
    assert "JBSWY3DPEHPK3PXP" not in stored
    assert decrypt_secret(stored) == "JBSWY3DPEHPK3PXP"
    assert decrypt_secret("JBSWY3DPEHPK3PXP") == "JBSWY3DPEHPK3PXP"  # ancienne valeur en clair
    assert encrypt_secret("") == ""


def test_undecryptable_value_reads_as_empty():
    """SECRET_KEY changée : la valeur est illisible, traitée comme absente (jamais une exception)."""
    assert decrypt_secret(ENCRYPTED_PREFIX + "pas-un-jeton-fernet") == ""


def test_totp_secret_is_encrypted_and_login_still_works(client, db_session):
    setup = client.post("/auth/totp/setup", json={"current_password": "admin"}).json()
    secret = setup["secret"]
    assert _raw(db_session, "totp_pending_secret").startswith(ENCRYPTED_PREFIX)
    code = core_totp.code_for(secret, time.time() - core_totp.PERIOD)
    assert client.post("/auth/totp/enable", json={"code": code}).status_code == 200
    db_session.expire_all()
    raw = _raw(db_session, core_totp.SECRET_KEY_SETTING)
    assert raw.startswith(ENCRYPTED_PREFIX)
    assert secret not in raw
    assert get_secret_setting(db_session, core_totp.SECRET_KEY_SETTING) == secret
    assert core_totp.check_second_factor(db_session, core_totp.code_for(secret))


def test_plain_totp_secret_from_an_older_version_still_verifies(db_session):
    secret = "JBSWY3DPEHPK3PXP"
    set_setting(db_session, core_totp.SECRET_KEY_SETTING, secret)
    assert core_totp.is_enabled(db_session)
    assert core_totp.check_second_factor(db_session, core_totp.code_for(secret))


def test_notification_tokens_are_encrypted_at_rest(db_session):
    notifications.save_settings(db_session, {"ntfy_token": "tk_secret_ntfy", "telegram_bot_token": "123:ABC"})
    assert _raw(db_session, "notify.ntfy.token").startswith(ENCRYPTED_PREFIX)
    assert "123:ABC" not in _raw(db_session, "notify.telegram.bot_token")
    loaded = notifications.load_settings(db_session)
    assert (loaded.ntfy_token, loaded.telegram_bot_token) == ("tk_secret_ntfy", "123:ABC")
    # Un jeton renvoyé masqué garde sa valeur
    notifications.save_settings(db_session, {"ntfy_token": notifications.mask_secret("tk_secret_ntfy")})
    assert notifications.load_settings(db_session).ntfy_token == "tk_secret_ntfy"
    assert get_setting(db_session, "notify.ntfy.token") != "tk_secret_ntfy"
