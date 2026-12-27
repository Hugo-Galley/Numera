"""Administration mono-utilisateur : profil, sessions, jetons MCP, remise à zéro, sauvegardes.

Les refus liés au mot de passe sont des 400, jamais 401/403 : le client API déconnecte sur ces codes.
"""
import os
import subprocess
import sys
import time
from datetime import timedelta
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.core import security
from app.core.config import settings
from app.core.errors import BusinessRuleError, ExternalTimeoutError, InternalError, InvalidOperationError, NotFoundError
from app.core.i18n import tr
from app.core.logging import get_logger
from app.core.mcp_tokens import generate_token, hash_token
from app.core.migrations import run_migrations
from app.core.time import utcnow_naive
from app.core.totp import check_second_factor, is_enabled
from app.db.session import SessionLocal, engine
from app.db.system_settings import get_setting, set_setting
from app.integrations.backup import backup_status, request_manual_backup, snapshot_database
from app.models.login_event import LoginEvent
from app.models.mcp_token import McpToken
from app.repositories.systeme import admin as repo
from app.repositories.systeme import maintenance
from app.schemas.admin import AdminProfile, AdminProfileUpdate, BackupStatus, McpTokenCreate, McpTokenCreated, McpTokenRead
from app.services.systeme.seeds import seed_default_categories

logger = get_logger(__name__)

MIN_PASSWORD_LENGTH = 8
RESET_CONFIRMATION_CODE = "EFFACER"
BACKUP_SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "backup.py"
BACKUP_TIMEOUT_SECONDS = 180
BACKUP_POLL_SECONDS = 0.5


def _password_ok(db: Session, password: str | None) -> bool:
    current_hash = get_setting(db, "admin_password_hash", settings.ADMIN_PASSWORD_HASH)
    if not password:
        return False
    return security.verify_password(password, current_hash)


def require_current_password(db: Session, password: str | None) -> None:
    if not _password_ok(db, password):
        raise InvalidOperationError(tr("errors.current_password_wrong"))


def require_reauth(db: Session, password: str | None, code: str | None) -> None:
    """Mot de passe, plus code TOTP (ou de secours) si la double authentification est active."""
    require_current_password(db, password)
    if is_enabled(db) and not (code and check_second_factor(db, code)):
        raise InvalidOperationError(tr("errors.totp_code_wrong"))
    db.commit()  # étape TOTP ou code de secours consommé : enregistré tout de suite (anti-rejeu)


def get_admin_profile(db: Session) -> AdminProfile:
    return AdminProfile(
        username=get_setting(db, "admin_username", settings.ADMIN_USERNAME),
        profile_picture_url=get_setting(db, "profile_picture_url"),
        mcp_enabled=get_setting(db, "mcp_enabled", "true").lower() == "true",
        privacy_on_start=get_setting(db, "ui.privacy_on_start", "false").lower() == "true",
    )


def update_admin_profile(db: Session, profile_in: AdminProfileUpdate) -> AdminProfile:
    current_username = get_setting(db, "admin_username", settings.ADMIN_USERNAME)
    username_changed = bool(profile_in.username) and profile_in.username != current_username
    if username_changed or profile_in.password:
        # Un token volé ne doit pas suffire à prendre le contrôle du compte
        require_current_password(db, profile_in.current_password)
    if profile_in.password and len(profile_in.password) < MIN_PASSWORD_LENGTH:
        raise BusinessRuleError(tr("errors.password_too_short", min=MIN_PASSWORD_LENGTH))
    if profile_in.password and security.is_password_too_long(profile_in.password):
        raise BusinessRuleError(tr("errors.password_too_long", max=security.MAX_PASSWORD_BYTES))

    if profile_in.username:
        set_setting(db, "admin_username", profile_in.username)
    if profile_in.password:
        set_setting(db, "admin_password_hash", security.get_password_hash(profile_in.password))
        # Les sessions ouvertes avant ce changement ne sont plus valides (un jeton volé ne survit pas)
        set_setting(db, "auth_valid_after", str(int(time.time())))
    if profile_in.profile_picture_url is not None:
        set_setting(db, "profile_picture_url", profile_in.profile_picture_url)
    if profile_in.mcp_enabled is not None:
        set_setting(db, "mcp_enabled", "true" if profile_in.mcp_enabled else "false")
    if profile_in.privacy_on_start is not None:
        set_setting(db, "ui.privacy_on_start", "true" if profile_in.privacy_on_start else "false")
    db.commit()
    return get_admin_profile(db)


def list_login_events(db: Session, limit: int) -> list[LoginEvent]:
    """Dernières tentatives de connexion, réussies ou non (les plus récentes d'abord)."""
    return repo.recent_login_events(db, max(1, min(limit, 200)))


def logout_all_sessions(db: Session) -> dict[str, Any]:
    """Invalide toutes les sessions ouvertes, y compris celle-ci (les tokens MCP ne sont pas concernés)."""
    set_setting(db, "auth_valid_after", str(int(time.time()) + 1))
    db.commit()
    logger.info("Toutes les sessions ont été déconnectées")
    return {"ok": True}


def list_mcp_tokens(db: Session) -> list[McpToken]:
    return repo.mcp_tokens(db)


def create_mcp_token(db: Session, payload: McpTokenCreate) -> McpTokenCreated:
    require_current_password(db, payload.current_password)
    token = generate_token()
    expires_at = None if payload.expires_in_days is None else utcnow_naive() + timedelta(days=payload.expires_in_days)
    record = McpToken(
        name=payload.name.strip(), token_hash=hash_token(token), token_prefix=token[:8], expires_at=expires_at,
        can_write=payload.can_write,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return McpTokenCreated(**McpTokenRead.model_validate(record).model_dump(), token=token)


def revoke_mcp_token(db: Session, token_id: int) -> None:
    record = repo.get_mcp_token(db, token_id)
    if record is None:
        raise NotFoundError(tr("errors.token_not_found"))
    db.delete(record)
    db.commit()


def _snapshot_before_reset() -> None:
    """Filet de sécurité : instantané de la base SQLite avant de tout effacer (sinon, reset annulé)."""
    db_file = engine.url.database
    if engine.url.get_backend_name() != "sqlite" or not db_file or not Path(db_file).exists():
        return
    try:
        backup = snapshot_database(db_file, Path(db_file).resolve().parent / "backups", prefix="pre-reset")
        logger.info("Instantané avant reset : %s", backup.name)
    except Exception:
        logger.exception("Instantané avant reset impossible : reset annulé")
        raise InternalError(tr("errors.backup_before_reset_failed")) from None


def reset_database(db: Session, confirm: bool, confirmation_code: str | None, current_password: str | None) -> dict[str, Any]:
    if not confirm:
        raise InvalidOperationError(tr("errors.confirmation_required"))
    if confirmation_code != RESET_CONFIRMATION_CODE:
        raise InvalidOperationError(tr("errors.reset_confirmation_code"))
    require_current_password(db, current_password)
    _snapshot_before_reset()

    db.close()
    with engine.connect() as connection:
        maintenance.drop_schema(connection)
        connection.commit()

    run_migrations()
    seed_db = SessionLocal()
    try:
        seed_default_categories(seed_db)
    finally:
        seed_db.close()
    return {"status": "ok"}


def _run_backup_in_backup_container() -> dict[str, Any]:
    """Mode `signal` (prod) : BACKUP_KEY et GITHUB_BACKUP_TOKEN ne sont que dans le conteneur `backup`."""
    answer = request_manual_backup(BACKUP_TIMEOUT_SECONDS, BACKUP_POLL_SECONDS)
    if answer is None:
        raise ExternalTimeoutError(tr("errors.backup_timeout"))
    if not answer.get("ok"):
        detail = answer.get("error") or tr("errors.backup_failed")
        logger.error("Sauvegarde manuelle en échec : %s", detail)
        raise InternalError(detail)  # 500 et non 401/403 : le client API déconnecte sur ces codes
    return {"ok": True, "github": bool(answer.get("github"))}


def run_backup_now() -> dict[str, Any]:
    """Sauvegarde chiffrée + envoi GitHub si configuré, attendue jusqu'à la fin.

    `BACKUP_TRIGGER_MODE=signal` (compose de prod) : demandée au conteneur `backup` ; sinon (dev
    local) `scripts/backup.py` est lancé ici.
    """
    if os.getenv("BACKUP_TRIGGER_MODE", "local") == "signal":
        return _run_backup_in_backup_container()
    try:
        result = subprocess.run(
            [sys.executable, str(BACKUP_SCRIPT)],
            check=False, capture_output=True,
            text=True,
            timeout=BACKUP_TIMEOUT_SECONDS,
            env={**os.environ, "BACKUP_TRIGGER": "manual"},
        )
    except subprocess.TimeoutExpired:
        raise ExternalTimeoutError(tr("errors.backup_timeout")) from None
    if result.returncode != 0:
        errors = [line for line in result.stderr.splitlines() if "ERROR" in line]
        detail = errors[-1].split("ERROR - ", 1)[-1] if errors else tr("errors.backup_failed")
        logger.error("Sauvegarde manuelle en échec (code %s) : %s", result.returncode, detail)
        raise InternalError(detail)  # 500 et non 401/403 : le client API déconnecte sur ces codes
    return {"ok": True, "github": bool(os.getenv("GITHUB_BACKUP_REPO", "").strip())}


def get_backup_status() -> BackupStatus:
    """Dernière sauvegarde, envoi GitHub et retard éventuel (lus dans BACKUP_DIR)."""
    return BackupStatus.model_validate(backup_status())
