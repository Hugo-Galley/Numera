import datetime
import json
import logging
import os
import sqlite3
import sys
from pathlib import Path
from typing import Any

from cryptography.fernet import Fernet

# Configuration
DB_PATH = os.getenv("DB_PATH", "/app/data/suivi_budget.db")
BACKUP_DIR = os.getenv("BACKUP_DIR", "/app/backups")
RETENTION_DAYS = int(os.getenv("RETENTION_DAYS", "7"))
BACKUP_KEY = os.getenv("BACKUP_KEY")
APP_ENV = os.getenv("APP_ENV", "dev")

INSECURE_BACKUP_KEYS = {"", "generate-a-fernet-key-using-python"}

# Lu par l'API (`GET /admin/backup/status`) pour l'état affiché dans Paramètres → Données
STATUS_FILE = Path(BACKUP_DIR) / "status.json"
# auto (conteneur `backup`, toutes les 24 h) ou manual (bouton « Sauvegarder maintenant »)
TRIGGER = os.getenv("BACKUP_TRIGGER", "auto")

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')


def _snapshot_database(dest: str) -> None:
    """Copie cohérente de la base via l'API de backup SQLite.

    Une simple copie du fichier .db est incorrecte en mode WAL : les écritures récentes
    sont encore dans le fichier -wal et la copie peut être incohérente.
    """
    source = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True, timeout=30)
    try:
        target = sqlite3.connect(dest)
        try:
            source.backup(target)
        finally:
            target.close()
    finally:
        source.close()

    check = sqlite3.connect(dest)
    try:
        result = check.execute("PRAGMA integrity_check").fetchone()[0]
    finally:
        check.close()
    if result != "ok":
        raise RuntimeError(f"Backup integrity check failed: {result}")


def write_status(**fields: Any) -> None:
    """Fusionne `fields` dans status.json, sans jamais faire échouer la sauvegarde."""
    try:
        status = json.loads(STATUS_FILE.read_text()) if STATUS_FILE.exists() else {}
    except (OSError, ValueError):
        status = {}
    status.update(fields)
    try:
        STATUS_FILE.parent.mkdir(parents=True, exist_ok=True)
        STATUS_FILE.write_text(json.dumps(status, indent=2))
    except OSError as exc:
        logging.warning(f"Could not write backup status: {exc}")


def _now_iso() -> str:
    return datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds")


def create_backup() -> str:
    """Crée un backup et renvoie son chemin ; lève une exception en cas d'échec."""
    # Une sauvegarde en clair finit souvent hors de la machine (disque externe, GitHub) : refusée
    # partout sauf dans les tests
    if APP_ENV != "test" and (BACKUP_KEY or "") in INSECURE_BACKUP_KEYS:
        raise RuntimeError("BACKUP_KEY must be configured (unencrypted backups are only allowed in tests)")
    if not os.path.exists(DB_PATH):
        raise FileNotFoundError(f"Database not found at {DB_PATH}")

    # Valide la clé avant toute écriture : une clé invalide ne doit pas produire de fichier inutilisable
    fernet = None
    if BACKUP_KEY and BACKUP_KEY not in INSECURE_BACKUP_KEYS:
        fernet = Fernet(BACKUP_KEY.encode())

    os.makedirs(BACKUP_DIR, exist_ok=True)

    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = Path(BACKUP_DIR) / f"suivi_budget_{timestamp}.db"
    temp_path = f"{backup_path}.tmp"
    moved = False  # le fichier temporaire a pris sa place définitive : rien à nettoyer

    try:
        _snapshot_database(temp_path)
        logging.info(f"Created consistent snapshot: {temp_path}")

        if fernet:
            with open(temp_path, "rb") as f:
                encrypted_data = fernet.encrypt(f.read())
            final_path = f"{backup_path}.enc"
            with open(final_path, "wb") as f:
                f.write(encrypted_data)
            logging.info(f"Backup encrypted and saved to {final_path}")
        else:
            final_path = str(backup_path)
            os.replace(temp_path, final_path)
            moved = True
            logging.warning(f"Backup saved UNENCRYPTED to {final_path} (no BACKUP_KEY)")
    finally:
        if not moved and os.path.exists(temp_path):
            os.remove(temp_path)
    return final_path


def cleanup_old_backups() -> None:
    """Supprime les backups plus vieux que RETENTION_DAYS, en gardant toujours le plus récent."""
    logging.info(f"Cleaning up backups older than {RETENTION_DAYS} days...")
    cutoff = datetime.datetime.now() - datetime.timedelta(days=RETENTION_DAYS)

    backups = sorted(
        (p for p in Path(BACKUP_DIR).iterdir() if p.is_file() and p.name.startswith("suivi_budget_")),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    for file_path in backups[1:]:  # le plus récent est toujours conservé
        if datetime.datetime.fromtimestamp(file_path.stat().st_mtime) < cutoff:
            logging.info(f"Deleting old backup: {file_path.name}")
            file_path.unlink()


if __name__ == "__main__":
    logging.info("Starting backup process...")
    write_status(last_attempt_at=_now_iso(), last_trigger=TRIGGER,
                 github_configured=bool(os.getenv("GITHUB_BACKUP_REPO", "").strip()))
    try:
        final_path = create_backup()
    except Exception as exc:
        # Échec visible (code de sortie != 0) et AUCUN nettoyage : on ne supprime pas
        # les anciens backups tant qu'on n'est pas sûr d'en avoir un récent valide.
        logging.error(f"Backup failed: {exc}")
        write_status(last_error=str(exc)[:300], last_error_at=_now_iso())
        sys.exit(1)
    success = {"last_success_at": _now_iso(), "last_file": Path(final_path).name, "last_error": None}
    if TRIGGER == "auto":
        success["last_auto_success_at"] = success["last_success_at"]
    write_status(**success)
    cleanup_old_backups()
    try:
        from git_sync import sync_backups
        if sync_backups():
            write_status(github_last_sync_at=_now_iso(), github_error=None)
    except Exception as exc:
        # Le backup local est bon ; l'envoi distant échoue visiblement sans l'annuler.
        logging.error(f"GitHub sync failed: {exc}")
        write_status(github_error=str(exc)[:300], github_error_at=_now_iso())
        sys.exit(2)
    logging.info("Backup process completed.")
