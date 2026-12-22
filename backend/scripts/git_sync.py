"""Envoie les sauvegardes chiffrées vers un dépôt GitHub privé dédié.

Variables d'environnement :
- `GITHUB_BACKUP_REPO` : `owner/nom` du dépôt (ex. `Hugo-Galley/numera-backups`). Vide = synchro désactivée.
- `GITHUB_BACKUP_TOKEN` : token GitHub (fine-grained, droit « Contents: read/write » sur ce seul dépôt).
- `BACKUP_KEY` : obligatoire, seuls les fichiers `.enc` sont envoyés (jamais de base en clair sur GitHub).
"""
import base64
import contextlib
import datetime
import logging
import os
import shutil
import subprocess
from pathlib import Path

BACKUP_DIR = Path(os.getenv("BACKUP_DIR", "/app/backups"))
REPO = os.getenv("GITHUB_BACKUP_REPO", "").strip()
TOKEN = os.getenv("GITHUB_BACKUP_TOKEN", "").strip()
WORK_DIR = BACKUP_DIR / ".git-sync"
BRANCH = "main"
KEEP_DAYS = int(os.getenv("GITHUB_BACKUP_KEEP_DAYS", "30"))


def _git(*args: str, cwd: Path | None = None) -> str:
    # Le token passe par un en-tête http fourni par l'environnement du processus git : ni dans l'URL, ni
    # dans les logs, ni dans argv (visible par `ps` / /proc/<pid>/cmdline).
    auth = base64.b64encode(f"x-access-token:{TOKEN}".encode()).decode()
    env = {
        **os.environ,
        "GIT_CONFIG_COUNT": "1",
        "GIT_CONFIG_KEY_0": "http.extraheader",
        "GIT_CONFIG_VALUE_0": f"Authorization: Basic {auth}",
    }
    result = subprocess.run(["git", *args], cwd=cwd, check=False, capture_output=True, text=True, env=env)
    if result.returncode != 0:
        # stderr peut citer l'URL mais pas l'en-tête ; on masque le token par prudence.
        raise RuntimeError(f"git {args[0]} : {result.stderr.replace(TOKEN, '***').strip()}")
    return result.stdout


def _prepare_clone() -> None:
    url = os.getenv("GITHUB_BACKUP_URL") or f"https://github.com/{REPO}.git"  # surchargeable pour les tests
    if (WORK_DIR / ".git").exists():
        _git("fetch", "origin", cwd=WORK_DIR)
        with contextlib.suppress(RuntimeError):  # dépôt encore vide
            _git("reset", "--hard", f"origin/{BRANCH}", cwd=WORK_DIR)
        return
    shutil.rmtree(WORK_DIR, ignore_errors=True)
    WORK_DIR.mkdir(parents=True)
    _git("init", "-b", BRANCH, cwd=WORK_DIR)
    _git("remote", "add", "origin", url, cwd=WORK_DIR)
    _git("config", "user.name", "Numera backup", cwd=WORK_DIR)
    _git("config", "user.email", "backup@numera.local", cwd=WORK_DIR)
    try:
        _git("fetch", "origin", cwd=WORK_DIR)
        _git("reset", "--hard", f"origin/{BRANCH}", cwd=WORK_DIR)
    except RuntimeError:  # dépôt vide : premier push
        pass


def _backup_day(path: Path) -> str:
    """`suivi_budget_AAAAMMJJ_HHMMSS.db.enc` -> `AAAAMMJJ`."""
    return path.name.split("_")[2]


def _select_for_github(files: list[Path]) -> dict[str, Path]:
    """Une sauvegarde par jour (la dernière), sur KEEP_DAYS jours : `AAAA-MM/<fichier>` -> source."""
    cutoff = (datetime.date.today() - datetime.timedelta(days=KEEP_DAYS)).strftime("%Y%m%d")
    latest_per_day: dict[str, Path] = {}
    # Le nom contient l'horodatage : l'ordre alphabétique est chronologique
    for path in sorted(files, key=lambda p: p.name):
        day = _backup_day(path)
        if day >= cutoff:
            latest_per_day[day] = path
    return {f"{day[:4]}-{day[4:6]}/{path.name}": path for day, path in latest_per_day.items()}


def _merge_into_clone(local: list[Path]) -> None:
    """Fusionne les sauvegardes locales avec celles du dépôt, puis retire celles que la sélection écarte.

    Le dossier local ne fait pas foi pour l'historique : il est purgé à RETENTION_DAYS, et vide après une
    réinstallation.
    """
    remote = list(WORK_DIR.glob("**/suivi_budget_*.db.enc"))
    selected = _select_for_github([*local, *remote])  # à nom égal, la copie déjà dans le dépôt l'emporte
    for rel, source in selected.items():
        if source not in remote:
            (WORK_DIR / rel).parent.mkdir(exist_ok=True)
            shutil.copy2(source, WORK_DIR / rel)
    kept = set(selected.values())
    for path in remote:
        if path not in kept:
            path.unlink()


def sync_backups() -> bool:
    """Ajoute les sauvegardes chiffrées locales au dépôt GitHub (KEEP_DAYS jours). False si désactivé."""
    if not REPO:
        return False
    if not TOKEN:
        raise RuntimeError("GITHUB_BACKUP_TOKEN manquant")
    encrypted = sorted(BACKUP_DIR.glob("suivi_budget_*.db.enc"))
    if not encrypted:
        raise RuntimeError("Aucune sauvegarde chiffrée à envoyer (BACKUP_KEY configurée ?)")

    _prepare_clone()
    _merge_into_clone(encrypted)

    _git("add", "-A", cwd=WORK_DIR)
    if not _git("status", "--porcelain", cwd=WORK_DIR).strip():
        logging.info("Dépôt GitHub déjà à jour.")
        return True
    _git("commit", "-m", f"Sauvegarde {encrypted[-1].name}", cwd=WORK_DIR)
    _git("push", "origin", f"HEAD:{BRANCH}", cwd=WORK_DIR)
    logging.info(f"Sauvegardes envoyées vers github.com/{REPO}")
    return True
