"""Rétention du dépôt GitHub des sauvegardes : `GITHUB_BACKUP_KEEP_DAYS` s'applique au dépôt, pas au dossier local
(purgé à `RETENTION_DAYS`, et vide après une réinstallation). Le dépôt distant est ici un dépôt git nu local."""
import subprocess
import sys
from datetime import timedelta
from pathlib import Path

import pytest

from tests.clock import FROZEN_NOW

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import git_sync

pytestmark = pytest.mark.usefixtures("frozen_clock")


def _name(days_ago: int, time: str = "030000") -> str:
    return f"suivi_budget_{FROZEN_NOW - timedelta(days=days_ago):%Y%m%d}_{time}.db.enc"


def _git(*args: str, cwd: Path) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


class Remote:
    def __init__(self, path: Path) -> None:
        self.path = path
        path.mkdir()
        _git("init", "--bare", "-b", "main", cwd=path)

    def files(self) -> dict[str, str]:
        """`AAAA-MM/<fichier>` -> contenu, sur la branche `main`."""
        paths = _git("ls-tree", "-r", "--name-only", "main", cwd=self.path).split()
        return {p: _git("show", f"main:{p}", cwd=self.path) for p in paths}

    def names(self) -> set[str]:
        return {Path(p).name for p in self.files()}

    def commits(self) -> int:
        return int(_git("rev-list", "--count", "main", cwd=self.path))


@pytest.fixture
def remote(tmp_path, monkeypatch) -> Remote:
    bare = Remote(tmp_path / "remote.git")
    monkeypatch.setenv("GITHUB_BACKUP_URL", str(bare.path))
    monkeypatch.setattr(git_sync, "REPO", "owner/backups")
    monkeypatch.setattr(git_sync, "TOKEN", "jeton-de-test")
    monkeypatch.setattr(git_sync, "KEEP_DAYS", 30)
    return bare


@pytest.fixture
def install(tmp_path, monkeypatch):
    """Démarre une installation neuve : dossier de sauvegardes local avec ces seuls fichiers, sans clone."""
    def _install(label: str, names: list[str]) -> Path:
        backups = tmp_path / label
        backups.mkdir()
        for name in names:
            (backups / name).write_text(f"{label}:{name}")
        monkeypatch.setattr(git_sync, "BACKUP_DIR", backups)
        monkeypatch.setattr(git_sync, "WORK_DIR", backups / ".git-sync")
        return backups
    return _install


def test_history_survives_a_reinstallation_with_an_empty_local_folder(remote, install):
    install("ancienne", [_name(d) for d in range(1, 21)])
    git_sync.sync_backups()
    assert len(remote.names()) == 20

    install("neuve", [_name(0)])
    git_sync.sync_backups()

    assert remote.names() == {_name(d) for d in range(21)}
    assert remote.files()[f"2026-11/{_name(1)}"] == f"ancienne:{_name(1)}"


def test_history_outlives_the_local_rotation(remote, install):
    backups = install("locale", [_name(d) for d in range(1, 11)])
    git_sync.sync_backups()
    for days_ago in range(7, 11):  # rotation locale de backup.py (RETENTION_DAYS=7)
        (backups / _name(days_ago)).unlink()
    (backups / _name(0)).write_text("nouvelle")

    git_sync.sync_backups()

    assert remote.names() == {_name(d) for d in range(11)}


def test_only_backups_older_than_keep_days_are_removed(remote, install, frozen_clock):
    install("ancienne", [_name(d) for d in range(20)])
    git_sync.sync_backups()

    frozen_clock.move_to(FROZEN_NOW + timedelta(days=15))
    install("neuve", [_name(-15)])
    git_sync.sync_backups()

    # Aujourd'hui = J+15 : 30 jours en arrière mènent à J−15, encore gardé
    assert remote.names() == {_name(d) for d in range(16)} | {_name(-15)}


def test_one_backup_per_day_the_latest_wherever_it_comes_from(remote, install):
    install("matin", [_name(0, "080000"), _name(1, "220000")])
    git_sync.sync_backups()
    install("soir", [_name(0, "200000"), _name(1, "060000")])
    git_sync.sync_backups()

    assert remote.names() == {_name(0, "200000"), _name(1, "220000")}


def test_nothing_is_committed_when_the_repository_is_up_to_date(remote, install):
    install("locale", [_name(0), _name(1)])
    git_sync.sync_backups()
    git_sync.sync_backups()
    assert remote.commits() == 1
