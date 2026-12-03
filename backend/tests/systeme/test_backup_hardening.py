"""Sauvegardes : refus sans BACKUP_KEY hors tests (F3) et sauvegarde manuelle déclenchée par le
conteneur `backup`, seul à détenir BACKUP_KEY et GITHUB_BACKUP_TOKEN (F4)."""
import json
import os
import sqlite3
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from scripts import backup_scheduler

BACKEND = Path(__file__).resolve().parents[2]


def _db(path: Path) -> Path:
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE t (x INTEGER)")
    con.commit()
    con.close()
    return path


@pytest.mark.parametrize("app_env", ["dev", "prod"])
def test_backup_without_key_is_refused_outside_tests(tmp_path, app_env):
    backup_dir = tmp_path / "backups"
    env = {**os.environ, "DB_PATH": str(_db(tmp_path / "app.db")), "BACKUP_DIR": str(backup_dir),
           "APP_ENV": app_env, "PYTHONPATH": str(BACKEND), "BACKUP_KEY": "", "GITHUB_BACKUP_REPO": ""}
    result = subprocess.run([sys.executable, "scripts/backup.py"], cwd=BACKEND, env=env, capture_output=True, text=True,
                            check=False)
    assert result.returncode == 1
    assert not list(backup_dir.glob("suivi_budget_*"))
    status = json.loads((backup_dir / "status.json").read_text())
    assert "BACKUP_KEY" in status["last_error"]
    assert status["github_configured"] is False  # lu par le backend, qui n'a plus GITHUB_BACKUP_REPO


def test_scheduler_runs_a_requested_backup_and_writes_the_result(tmp_path):
    requests = backup_scheduler.request_dir(tmp_path)
    requests.mkdir()
    (requests / "abc123.request").write_text("")
    runs = []

    def fake_backup(trigger: str) -> subprocess.CompletedProcess:
        runs.append(trigger)
        return subprocess.CompletedProcess([], 2, "", "x - ERROR - GitHub sync failed: boom")

    assert backup_scheduler.process_requests(tmp_path, fake_backup) == 1
    assert runs == ["manual"]
    assert not (requests / "abc123.request").exists()
    result = json.loads((requests / "abc123.done").read_text())
    assert result == {"ok": False, "error": "GitHub sync failed: boom", "github": False}
    assert backup_scheduler.process_requests(tmp_path, fake_backup) == 0  # rien de nouveau


def test_manual_backup_goes_through_the_backup_container(client, monkeypatch, tmp_path):
    """Mode signal (prod) : le backend dépose une demande et attend la réponse du conteneur backup."""
    from app.services.systeme import admin

    monkeypatch.setenv("BACKUP_DIR", str(tmp_path))
    monkeypatch.setenv("BACKUP_TRIGGER_MODE", "signal")
    monkeypatch.setattr(admin, "BACKUP_POLL_SECONDS", 0.01)
    monkeypatch.setattr(admin.subprocess, "run", lambda *a, **k: pytest.fail("pas de sous-processus en mode signal"))

    def container() -> None:
        requests = backup_scheduler.request_dir(tmp_path)
        for _ in range(500):
            if requests.is_dir() and list(requests.glob("*.request")):
                break
            threading.Event().wait(0.01)
        backup_scheduler.process_requests(
            tmp_path, lambda trigger: subprocess.CompletedProcess([], 0, "", ""), github_configured=True
        )

    worker = threading.Thread(target=container)
    worker.start()
    response = client.post("/admin/backup/run")
    worker.join()
    assert response.status_code == 200
    assert response.json() == {"ok": True, "github": True}
    assert not list(backup_scheduler.request_dir(tmp_path).iterdir())  # demande et réponse nettoyées


def test_manual_backup_times_out_without_backup_container(client, monkeypatch, tmp_path):
    from app.services.systeme import admin

    monkeypatch.setenv("BACKUP_DIR", str(tmp_path))
    monkeypatch.setenv("BACKUP_TRIGGER_MODE", "signal")
    monkeypatch.setattr(admin, "BACKUP_POLL_SECONDS", 0.01)
    monkeypatch.setattr(admin, "BACKUP_TIMEOUT_SECONDS", 0.05)
    assert client.post("/admin/backup/run").status_code == 504
    assert not list(backup_scheduler.request_dir(tmp_path).glob("*.request"))  # demande retirée
