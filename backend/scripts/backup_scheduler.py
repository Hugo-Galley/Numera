"""Conteneur `backup` : sauvegarde périodique, et sauvegarde manuelle demandée par l'interface.

Seul ce conteneur détient BACKUP_KEY et GITHUB_BACKUP_TOKEN. Le backend n'en a pas besoin : pour une
sauvegarde manuelle (`POST /admin/backup/run`), il dépose `<id>.request` dans `BACKUP_DIR/requests/`
(volume partagé) ; ce script la voit en moins de `POLL_SECONDS`, lance `backup.py`, puis écrit
`<id>.done` (JSON `ok`, `error`, `github`) que le backend lit et efface.
"""
import json
import logging
import os
import subprocess
import time
from collections.abc import Callable
from pathlib import Path

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

INTERVAL = int(os.getenv("BACKUP_INTERVAL_SECONDS", "86400"))  # 24 h par défaut
POLL_SECONDS = 2
BACKUP_SCRIPT = Path(__file__).resolve().parent / "backup.py"

BackupRunner = Callable[[str], "subprocess.CompletedProcess[str]"]


def request_dir(backup_dir: Path | str) -> Path:
    return Path(backup_dir) / "requests"


def run_backup(trigger: str = "auto") -> "subprocess.CompletedProcess[str]":
    logging.info("Triggering backup script (%s)...", trigger)
    result = subprocess.run(
        ["python", str(BACKUP_SCRIPT)], capture_output=True, text=True, check=False,
        env={**os.environ, "BACKUP_TRIGGER": trigger},
    )
    if result.stderr:
        logging.info(result.stderr.rstrip())
    if result.returncode == 0:
        logging.info("Backup script finished successfully.")
    else:
        logging.error("Backup script failed with exit code %s", result.returncode)
    return result


def _error_detail(result: "subprocess.CompletedProcess[str]") -> str | None:
    if result.returncode == 0:
        return None
    errors = [line for line in (result.stderr or "").splitlines() if "ERROR" in line]
    return errors[-1].split("ERROR - ", 1)[-1] if errors else "Backup failed"


def process_requests(backup_dir: Path | str, run: BackupRunner = run_backup, github_configured: bool | None = None) -> int:
    """Traite les demandes de sauvegarde manuelle en attente ; renvoie leur nombre."""
    if github_configured is None:
        github_configured = bool(os.getenv("GITHUB_BACKUP_REPO", "").strip())
    requests = request_dir(backup_dir)
    if not requests.is_dir():
        return 0
    handled = 0
    for request in sorted(requests.glob("*.request")):
        request.unlink(missing_ok=True)
        result = run("manual")
        answer = {"ok": result.returncode == 0, "error": _error_detail(result), "github": github_configured}
        done = request.with_suffix(".done")
        tmp = done.with_suffix(".tmp")
        tmp.write_text(json.dumps(answer))
        os.replace(tmp, done)
        handled += 1
    return handled


if __name__ == "__main__":
    backup_dir = os.getenv("BACKUP_DIR", "/app/backups")
    request_dir(backup_dir).mkdir(parents=True, exist_ok=True)
    logging.info("Backup scheduler started. Interval: %s seconds.", INTERVAL)
    run_backup()  # une fois au démarrage
    next_run = time.monotonic() + INTERVAL
    while True:
        process_requests(backup_dir)
        if time.monotonic() >= next_run:
            run_backup()
            next_run = time.monotonic() + INTERVAL
        time.sleep(POLL_SECONDS)
