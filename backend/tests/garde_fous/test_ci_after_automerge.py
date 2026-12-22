"""Une fusion faite par `GITHUB_TOKEN` (auto-merge Dependabot) n'émet pas d'événement `push` exploitable : la CI de
`main` doit être lancée explicitement, sinon le commit n'est jamais vérifié et `release.yml` refuse son tag."""
import os
import stat
import subprocess
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).parents[3]
WORKFLOWS = REPO_ROOT / ".github/workflows"
SCRIPT = REPO_ROOT / "scripts/ci/main_ci_after_automerge.sh"

# `gh` factice : répond depuis des variables d'environnement et note les lancements demandés.
FAKE_GH = """#!/usr/bin/env bash
case "$1 $2" in
  "pr list") printf '%s\\n' "$FAKE_MERGED" ;;
  "api "*) echo sha-main ;;
  "run list") [[ "$*" == *"--commit sha-main"* ]] || exit 9; printf '%s' "$FAKE_RUNS" ;;
  "workflow run") echo "$*" >> "$FAKE_LOG" ;;
  *) exit 8 ;;
esac
"""


def _load(name: str) -> dict:
    return yaml.safe_load((WORKFLOWS / name).read_text())


def _triggers(name: str) -> dict:
    return _load(name)[True]  # YAML 1.1 lit la clé `on` comme un booléen


@pytest.fixture
def run_script(tmp_path):
    def _run(**env: str) -> list[str]:
        gh = tmp_path / "gh"
        gh.write_text(FAKE_GH)
        gh.chmod(gh.stat().st_mode | stat.S_IXUSR)
        log = tmp_path / "log"
        log.touch()
        defaults = {"GITHUB_REPOSITORY": "o/r", "ATTEMPTS": "2", "DELAY": "0", "HEAD_BRANCH": "", "HEAD_SHA": "",
                    "FAKE_MERGED": "", "FAKE_RUNS": "", "FAKE_LOG": str(log)}
        subprocess.run(["bash", str(SCRIPT)], check=True, capture_output=True, text=True,
                       env={**os.environ, **defaults, **env, "PATH": f"{tmp_path}:{os.environ['PATH']}"})
        return log.read_text().splitlines()
    return _run


DISPATCH = ["workflow run ci.yml --repo o/r --ref main"]
PR = {"HEAD_BRANCH": "dependabot/uv/x", "HEAD_SHA": "sha-pr"}


def test_merged_pr_without_ci_on_main_starts_it(run_script):
    assert run_script(**PR, FAKE_MERGED="sha-pr") == DISPATCH


def test_ci_already_started_on_main_is_not_doubled(run_script):
    assert run_script(**PR, FAKE_MERGED="sha-pr", FAKE_RUNS="123") == []


def test_pr_left_open_starts_nothing(run_script):
    assert run_script(**PR, FAKE_MERGED="sha-ancienne-pr") == []


def test_scheduled_check_catches_a_missed_merge(run_script):
    assert run_script() == DISPATCH
    assert run_script(FAKE_RUNS="123") == DISPATCH  # rien de plus que le premier lancement


def test_workflows_are_wired():
    assert "workflow_dispatch" in _triggers("ci.yml")
    triggers = _triggers("main-ci-after-automerge.yml")
    assert triggers["workflow_run"] == {"workflows": [_load("ci.yml")["name"]], "types": ["completed"]}
    assert "schedule" in triggers
    workflow = (WORKFLOWS / "main-ci-after-automerge.yml").read_text()
    assert _load("main-ci-after-automerge.yml")["permissions"] == {"contents": "read"}
    assert "secrets." not in workflow  # le jeton du workflow suffit
    assert "ref:" not in workflow  # jamais le code de la PR : ce workflow a un jeton en écriture


def test_release_accepts_a_ci_started_that_way():
    release = (WORKFLOWS / "release.yml").read_text()
    assert "--event push" not in release
    assert 'select(.event == "push" or .event == "workflow_dispatch")' in release
