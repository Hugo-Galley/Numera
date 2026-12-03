"""Garde-fou des cliquets (scripts/quality/check_ratchets.py) : relâcher est refusé, resserrer est accepté."""
import importlib.util
from pathlib import Path

REPO_ROOT = Path(__file__).parents[3]

_spec = importlib.util.spec_from_file_location("check_ratchets", REPO_ROOT / "scripts/quality/check_ratchets.py")
cr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cr)


def test_new_key_and_higher_counter_fail():
    assert cr.json_regressions("b", {"a.py": 2}, {"a.py": 3})
    assert cr.json_regressions("b", {"a.py": 2}, {"a.py": 2, "b.py": 1})


def test_lowered_or_removed_baseline_passes():
    assert cr.json_regressions("b", {"a.py": 2, "b.py": 1}, {"a.py": 1}) == []


def test_nested_counters_are_compared():
    assert cr.json_regressions("b", {"a": {"x": 1}}, {"a": {"x": 2}})


def test_new_architecture_violation_fails():
    assert cr.line_regressions("arch", "a\n", "a\nb\n") == ["arch: nouvelle violation tolérée « b »"]
    assert cr.line_regressions("arch", "a\nb\n", "a\n") == []


def test_coverage_threshold_drop_fails_raise_passes():
    old, lower, higher = "fail_under = 93\n", "fail_under = 90\n", "fail_under = 95\n"
    assert cr.threshold_regressions("backend/.coveragerc", old, lower)
    assert cr.threshold_regressions("backend/.coveragerc", old, higher) == []


def test_vitest_thresholds():
    old = "thresholds: { statements: 45, lines: 45, branches: 34, functions: 37 },"
    assert cr.threshold_regressions("vitest.config.ts", old, old.replace("branches: 34", "branches: 30"))
    assert cr.threshold_regressions("vitest.config.ts", old, old.replace("lines: 45", "lines: 50")) == []
    assert cr.threshold_regressions("vitest.config.ts", old, "") != []


def test_current_tree_has_parsable_thresholds():
    assert "fail_under" in cr.thresholds("backend/.coveragerc", (REPO_ROOT / "backend/.coveragerc").read_text())
    assert len(cr.thresholds("vitest.config.ts", (REPO_ROOT / "frontend/vitest.config.ts").read_text())) == 4


def test_head_respects_ratchets_against_itself():
    assert cr.check("HEAD") == []


def test_deleted_file_fails(tmp_path):
    """Supprimer `.coveragerc` ou une baseline ne doit pas contourner le cliquet."""
    present = {"backend/.coveragerc": "fail_under = 93\n", "frontend/eslint-baseline.json": "{}"}
    (tmp_path / "frontend").mkdir()
    (tmp_path / "frontend/eslint-baseline.json").write_text("{}")
    problems = cr.check("BASE", root=tmp_path, show=lambda _base, path: present.get(path))
    assert problems == ["backend/.coveragerc: fichier supprimé (le cliquet qu'il porte disparaîtrait)"]


def test_file_absent_from_base_is_skipped(tmp_path):
    assert cr.check("BASE", root=tmp_path, show=lambda _base, _path: None) == []


def test_branch_coverage_cannot_be_turned_off():
    old = "[run]\nbranch = True\n[report]\nfail_under = 90\n"
    assert cr.threshold_regressions("backend/.coveragerc", old, old.replace("branch = True\n", ""))
    assert cr.threshold_regressions("backend/.coveragerc", "fail_under = 90\n", old) == []


RUFF = '[lint]\nselect = ["E", "S", "PL"]\nignore = ["E501"]\n[lint.per-file-ignores]\n"tests/*" = ["S101"]\n'


def test_ruff_select_removed_fails():
    assert cr.ruff_regressions("r", RUFF, RUFF.replace('"S", ', ""))
    assert cr.ruff_regressions("r", RUFF, RUFF.replace('"PL"', '"PLR"'))  # PLE, PLW ne sont plus couverts


def test_ruff_new_ignore_fails_unless_already_off():
    assert cr.ruff_regressions("r", RUFF, RUFF.replace('["E501"]', '["E501", "S608"]'))
    assert cr.ruff_regressions("r", RUFF, RUFF.replace('["E501"]', '["E501", "B008"]')) == []  # B non sélectionné


def test_ruff_per_file_ignore_fails_unless_narrowing_a_global_ignore():
    assert cr.ruff_regressions("r", RUFF, RUFF.replace('["S101"]', '["S101", "S608"]'))
    narrowed = RUFF.replace('["E501"]', "[]").replace('["S101"]', '["S101", "E501"]')
    assert cr.ruff_regressions("r", RUFF, narrowed) == []


def test_ruff_tightening_passes():
    assert cr.ruff_regressions("r", RUFF, RUFF.replace('"PL"]', '"PL", "DTZ"]').replace('["E501"]', "[]")) == []


MYPY = "[mypy]\nfiles = app\nstrict_equality = True\ndisallow_untyped_defs = True\n"


def test_mypy_strict_option_removed_or_disabled_fails():
    assert cr.mypy_regressions("m", MYPY, MYPY.replace("strict_equality = True\n", ""))
    assert cr.mypy_regressions("m", MYPY, MYPY.replace("strict_equality = True", "strict_equality = False"))
    assert cr.mypy_regressions("m", MYPY, MYPY + "[mypy-app.services.*]\ndisallow_untyped_defs = False\n")


def test_mypy_loosening_options_fail():
    assert cr.mypy_regressions("m", MYPY, MYPY + "ignore_missing_imports = True\n")
    assert cr.mypy_regressions("m", MYPY, MYPY + "[mypy-app.core.*]\nignore_errors = True\n")
    assert cr.mypy_regressions("m", MYPY, MYPY.replace("files = app", "files = app/core"))


def test_mypy_tightening_and_third_party_sections_pass():
    loose = MYPY + "ignore_missing_imports = True\n"
    scoped = MYPY + "extra_checks = True\n[mypy-yfinance.*]\nignore_missing_imports = True\n"
    assert cr.mypy_regressions("m", loose, scoped) == []
    assert cr.mypy_regressions("m", MYPY, MYPY.replace("app", "app, tests") + "[mypy-tests.*]\ndisallow_untyped_defs = False\n") == []


def test_code_size_limit_raised_fails():
    old = 'LIMITS = {"py_file": 400, "py_function": 80}\n'
    assert cr.code_size_regressions("c", old, old.replace("400", "450"))
    assert cr.code_size_regressions("c", old, 'LIMITS = {"py_file": 400}\n')
    assert cr.code_size_regressions("c", old, old.replace("80", "60")) == []


ESLINT = 'export default [{ ignores: ["dist"] }, { extends: [js.configs.recommended], rules: {\n  "a/b": "error",\n  "c": ["warn", {}],\n}}]\n'


def test_eslint_rule_weakened_fails():
    assert cr.eslint_regressions("e", ESLINT, ESLINT.replace('"a/b": "error"', '"a/b": "warn"'))
    assert cr.eslint_regressions("e", ESLINT, ESLINT.replace('  "c": ["warn", {}],\n', ""))
    assert cr.eslint_regressions("e", ESLINT, ESLINT.replace('["warn"', '["error"')) == []


def test_eslint_ignores_and_extends_fail():
    assert cr.eslint_regressions("e", ESLINT, ESLINT.replace('["dist"]', '["dist", "src/pages/**"]'))
    assert cr.eslint_regressions("e", ESLINT, ESLINT.replace("js.configs.recommended", ""))


def test_chunk_size_limit_raised_fails():
    assert cr.vite_regressions("v", "chunkSizeWarningLimit: 600,", "chunkSizeWarningLimit: 700,")
    assert cr.vite_regressions("v", "chunkSizeWarningLimit: 600,", "build: {}")
    assert cr.vite_regressions("v", "chunkSizeWarningLimit: 600,", "chunkSizeWarningLimit: 500,") == []


def test_current_tree_configs_are_parsed():
    """Les expressions régulières doivent trouver quelque chose dans les vrais fichiers, sinon le cliquet serait muet."""
    assert len(cr.eslint_rules((REPO_ROOT / cr.ESLINT_CONFIG).read_text())) >= 4
    assert cr.code_size_limits((REPO_ROOT / cr.CODE_SIZE_SCRIPT).read_text())
    assert cr.CHUNK_LIMIT.search((REPO_ROOT / cr.VITE_CONFIG).read_text())
    assert cr._mypy_sections((REPO_ROOT / cr.MYPY_CONFIG).read_text())["mypy"]["files"]
