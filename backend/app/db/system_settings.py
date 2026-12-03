from typing import Any

from sqlalchemy.orm import Session

from app.core.secret_box import decrypt_secret, encrypt_secret
from app.models.system_setting import SystemSetting


def get_setting(db: Session, key: str, default: Any = None) -> Any:
    setting = db.query(SystemSetting).filter(SystemSetting.key == key).first()
    return setting.value if setting else default

def set_setting(db: Session, key: str, value: str) -> SystemSetting:
    setting = db.query(SystemSetting).filter(SystemSetting.key == key).first()
    if setting:
        setting.value = value
    else:
        setting = SystemSetting(key=key, value=value)
        db.add(setting)
    db.flush()  # le commit revient au service appelant (plusieurs clés = une seule transaction)
    return setting


def get_secret_setting(db: Session, key: str) -> str:
    """Secret chiffré au repos (`core/secret_box.py`), rendu en clair ; vide s'il est absent ou illisible."""
    return decrypt_secret(get_setting(db, key))


def set_secret_setting(db: Session, key: str, value: str) -> SystemSetting:
    return set_setting(db, key, encrypt_secret(value))
