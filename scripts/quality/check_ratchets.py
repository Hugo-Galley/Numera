#!/usr/bin/env python3
"""Protège les cliquets : un changement ne peut ni relever une baseline, ni baisser un seuil, ni relâcher un outil.

Compare les fichiers du commit courant à ceux d'une référence (`git show BASE:chemin`) :
- baselines JSON (tailles, ESLint, code mort, bundle) : une clé nouvelle ou un compteur en hausse échoue ;
- baselines texte (une violation par ligne) : une ligne nouvelle échoue ;
- seuils de couverture (`fail_under`, `branch` backend, `thresholds` Vitest) : une valeur en baisse échoue ;
- réglages des outils : règle Ruff retirée de `select` ou ajoutée à `ignore` / `per-file-ignores`, option stricte
  de mypy retirée ou désactivée, module exclu, plafond de `check_code_size.py` relevé, règle ESLint affaiblie,
  `ignores` ESLint élargi, `chunkSizeWarningLimit` relevé.
Un fichier présent dans la base et supprimé échoue toujours (sinon supprimer le fichier contournerait le cliquet).
Resserrer (baisser une baseline, relever un seuil, activer une règle) est toujours accepté.

    python3 scripts/quality/check_ratchets.py --base origin/main   # PR : par rapport à la branche de base
    python3 scripts/quality/check_ratchets.py --base HEAD^         # push : par rapport au commit parent
"""
import argparse
import ast
import configparser
import json
import re
import subprocess
import sys
import tomllib
from collections.abc import Callable
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

JSON_BASELINES = (
    "scripts/quality/baselines/code_size_baseline.json",
    "scripts/quality/baselines/dead_code_allowlist.json",
    "scripts/quality/baselines/broad_except_baseline.json",
    "scripts/quality/baselines/bundle_size_budget.json",
    "frontend/eslint-baseline.json",
)
LINES_BASELINES = (
    "backend/tests/garde_fous/response_model_baseline.txt",
    "backend/tests/garde_fous/clock_baseline.txt",
)
COVERAGE_FILES = ("backend/.coveragerc", "frontend/vitest.config.ts")
RUFF_CONFIGS = ("backend/ruff.toml", "mcp-server/ruff.toml")
MYPY_CONFIG = "backend/mypy.ini"
CODE_SIZE_SCRIPT = "scripts/quality/check_code_size.py"
ESLINT_CONFIG = "frontend/eslint.config.js"
VITE_CONFIG = "frontend/vite.config.ts"

FAIL_UNDER = re.compile(r"^\s*fail_under\s*=\s*([\d.]+)", re.MULTILINE)
BRANCH_ON = re.compile(r"^\s*branch\s*=\s*(true|1|yes|on)\s*$", re.MULTILINE | re.IGNORECASE)
VITEST_THRESHOLD = re.compile(r"\b(statements|lines|branches|functions)\s*:\s*([\d.]+)")
VITEST_BLOCK = re.compile(r"thresholds\s*:\s*\{([^}]*)\}")
ESLINT_RULE = re.compile(r"""["']?([@\w/-]+)["']?\s*:\s*\[?\s*["'](error|warn|off)["']""")
ESLINT_RULES_BLOCK = re.compile(r"rules\s*:\s*\{(.*?)\n\s*\}", re.DOTALL)
ESLINT_LIST = re.compile(r"\b(ignores|extends)\s*:\s*\[([^\]]*)\]")
CHUNK_LIMIT = re.compile(r"chunkSizeWarningLimit\s*:\s*([\d_]+)")
SEVERITY = {"off": 0, "warn": 1, "error": 2}

# Options mypy qui ne peuvent que rester vraies une fois activées (dans [mypy] ou une section de module).
MYPY_STRICT = (
    "strict", "disallow_untyped_defs", "disallow_incomplete_defs", "disallow_untyped_calls", "disallow_untyped_decorators",
    "disallow_any_generics", "disallow_subclassing_any", "no_implicit_optional", "warn_return_any", "warn_unused_ignores",
    "warn_redundant_casts", "warn_unused_configs", "no_implicit_reexport", "check_untyped_defs", "strict_equality",
    "extra_checks", "warn_unreachable",
)
# Options mypy qui relâchent le contrôle quand elles passent à vrai.
MYPY_LOOSE = ("ignore_errors", "ignore_missing_imports", "follow_imports_for_stubs")


# --- Baselines et seuils -------------------------------------------------------------------------------------------

def json_regressions(path: str, old, new) -> list[str]:
    """Clés ajoutées ou compteurs augmentés dans `new` par rapport à `old` (récursif)."""
    problems: list[str] = []
    if isinstance(new, dict):
        old = old if isinstance(old, dict) else {}
        for key, value in new.items():
            if key not in old:
                problems.append(f"{path}: nouvelle entrée « {key} »")
            else:
                problems += json_regressions(f"{path}::{key}", old[key], value)
    elif isinstance(new, (int, float)) and isinstance(old, (int, float)) and new > old:
        problems.append(f"{path}: {old} -> {new}")
    return problems


def line_regressions(path: str, old: str, new: str) -> list[str]:
    before = {line.strip() for line in old.splitlines() if line.strip()}
    return [f"{path}: nouvelle violation tolérée « {line.strip()} »"
            for line in new.splitlines() if line.strip() and line.strip() not in before]


def thresholds(path: str, text: str) -> dict[str, float]:
    if path.endswith(".coveragerc"):
        found = {"fail_under": float(m[1])} if (m := FAIL_UNDER.search(text)) else {}
        return found | ({"branch": 1.0} if BRANCH_ON.search(text) else {})
    block = VITEST_BLOCK.search(text)
    return {k: float(v) for k, v in VITEST_THRESHOLD.findall(block[1])} if block else {}


def threshold_regressions(path: str, old: str, new: str) -> list[str]:
    before, after = thresholds(path, old), thresholds(path, new)
    problems = [f"{path}: seuil « {k} » baissé {v:g} -> {after[k]:g}" for k, v in before.items() if k in after and after[k] < v]
    problems += [f"{path}: seuil « {k} » supprimé" for k in before if k not in after]
    return problems


# --- Réglages des outils ------------------------------------------------------------------------------------------

def _covered(code: str, selectors: list[str]) -> bool:
    """Ruff : un code est couvert par un sélecteur qui en est un préfixe (`PL` couvre `PLR2004`, `ALL` tout)."""
    return any(s == "ALL" or code.startswith(s) for s in selectors)


def ruff_regressions(path: str, old: str, new: str) -> list[str]:
    """Règle sortie de `select`, ajoutée à `ignore`, ou ignorée sur un motif de fichier alors qu'elle s'y appliquait."""
    before, after = tomllib.loads(old).get("lint", {}), tomllib.loads(new).get("lint", {})
    old_select, new_select = before.get("select", []), after.get("select", [])
    old_ignore = before.get("ignore", [])
    old_pfi, new_pfi = before.get("per-file-ignores", {}), after.get("per-file-ignores", {})

    def enforced(code: str, pattern: str | None = None) -> bool:
        if not _covered(code, old_select) or _covered(code, old_ignore):
            return False
        return pattern is None or not _covered(code, old_pfi.get(pattern, []))

    problems = [f"{path}: « {s} » retiré de select" for s in old_select if not _covered(s, new_select)]
    problems += [f"{path}: « {c} » ajouté à ignore" for c in after.get("ignore", []) if enforced(c)]
    problems += [f"{path}: « {c} » ignoré pour « {p} »" for p, codes in new_pfi.items() for c in codes if enforced(c, p)]
    return problems


def _mypy_sections(text: str) -> dict[str, dict[str, str]]:
    parser = configparser.ConfigParser()
    parser.read_string(text)
    return {name: dict(parser[name]) for name in parser.sections()}


def _truthy(value: str | None) -> bool:
    return (value or "").strip().lower() in {"true", "1", "yes", "on"}


def _paths(value: str | None) -> set[str]:
    return {p.strip() for p in (value or "").replace("\n", ",").split(",") if p.strip()}


def mypy_regressions(path: str, old: str, new: str) -> list[str]:
    """Option stricte retirée ou passée à faux, option de relâchement activée, chemin sorti de `files`."""
    before, after = _mypy_sections(old), _mypy_sections(new)
    old_global, new_global = before.get("mypy", {}), after.get("mypy", {})
    checked = _paths(old_global.get("files"))
    problems = [f"{path}: « {p} » retiré de files" for p in checked - _paths(new_global.get("files"))]
    for section, options in after.items():
        if section != "mypy" and section.removeprefix("mypy-").split(".")[0] not in checked:
            continue  # module jamais contrôlé dans la base : ses réglages sont nouveaux, pas relâchés
        was = old_global | before.get(section, {})
        problems += [f"{path}: [{section}] {k} désactivé" for k in MYPY_STRICT
                     if k in options and _truthy(was.get(k)) and not _truthy(options[k])]
        problems += [f"{path}: [{section}] {k} activé" for k in MYPY_LOOSE if _truthy(options.get(k)) and not _truthy(was.get(k))]
    problems += [f"{path}: [mypy] {k} retiré" for k in MYPY_STRICT if _truthy(old_global.get(k)) and k not in new_global]
    return problems


def code_size_limits(text: str) -> dict[str, int]:
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "LIMITS" for t in node.targets):
            return ast.literal_eval(node.value)
    return {}


def code_size_regressions(path: str, old: str, new: str) -> list[str]:
    before, after = code_size_limits(old), code_size_limits(new)
    problems = [f"{path}: plafond « {k} » relevé {v} -> {after[k]}" for k, v in before.items() if k in after and after[k] > v]
    return problems + [f"{path}: plafond « {k} » supprimé" for k in before if k not in after]


def eslint_rules(text: str) -> dict[str, int]:
    return {rule: SEVERITY[level] for block in ESLINT_RULES_BLOCK.findall(text) for rule, level in ESLINT_RULE.findall(block)}


def _eslint_lists(text: str) -> dict[str, set[str]]:
    lists: dict[str, set[str]] = {"ignores": set(), "extends": set()}
    for key, body in ESLINT_LIST.findall(text):
        lists[key] |= {item.strip() for item in body.split(",") if item.strip()}
    return lists


def eslint_regressions(path: str, old: str, new: str) -> list[str]:
    before, after = eslint_rules(old), eslint_rules(new)
    problems = [f"{path}: règle « {r} » affaiblie ou retirée" for r, level in before.items() if after.get(r, 0) < level]
    old_lists, new_lists = _eslint_lists(old), _eslint_lists(new)
    problems += [f"{path}: « {i} » ajouté à ignores" for i in new_lists["ignores"] - old_lists["ignores"]]
    return problems + [f"{path}: « {e} » retiré de extends" for e in old_lists["extends"] - new_lists["extends"]]


def vite_regressions(path: str, old: str, new: str) -> list[str]:
    before, after = CHUNK_LIMIT.search(old), CHUNK_LIMIT.search(new)
    if not before:
        return []
    if not after:
        return [f"{path}: chunkSizeWarningLimit supprimé"]
    old_limit, new_limit = int(before[1].replace("_", "")), int(after[1].replace("_", ""))
    return [f"{path}: chunkSizeWarningLimit relevé {old_limit} -> {new_limit}"] if new_limit > old_limit else []


# --- Comparaison --------------------------------------------------------------------------------------------------

def _json_check(path: str, old: str, new: str) -> list[str]:
    return json_regressions(path, json.loads(old or "{}"), json.loads(new or "{}"))


def comparators() -> dict[str, Callable[[str, str, str], list[str]]]:
    table: dict[str, Callable[[str, str, str], list[str]]] = dict.fromkeys(JSON_BASELINES, _json_check)
    table |= dict.fromkeys(LINES_BASELINES, line_regressions)
    table |= dict.fromkeys(COVERAGE_FILES, threshold_regressions)
    table |= dict.fromkeys(RUFF_CONFIGS, ruff_regressions)
    return table | {MYPY_CONFIG: mypy_regressions, CODE_SIZE_SCRIPT: code_size_regressions,
                    ESLINT_CONFIG: eslint_regressions, VITE_CONFIG: vite_regressions}


def base_content(base: str, path: str) -> str | None:
    result = subprocess.run(["git", "show", f"{base}:{path}"], cwd=REPO_ROOT, capture_output=True, text=True, check=False)
    return result.stdout if result.returncode == 0 else None  # absent de la base : rien à comparer


def check(base: str, root: Path = REPO_ROOT, show: Callable[[str, str], str | None] = base_content) -> list[str]:
    problems: list[str] = []
    for path, compare in comparators().items():
        old = show(base, path)
        if old is None:
            continue
        file = root / path
        if not file.exists():
            problems.append(f"{path}: fichier supprimé (le cliquet qu'il porte disparaîtrait)")
            continue
        problems += compare(path, old, file.read_text())
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base", required=True, help="référence git de comparaison (ex. origin/main, HEAD^)")
    problems = check(parser.parse_args().base)
    if problems:
        print("Cliquets relâchés (baseline relevée, seuil baissé, outil relâché ou fichier supprimé) :")
        print("\n".join(f"  - {p}" for p in problems))
        print("Corriger le code plutôt que la baseline ; ne jamais relever un cliquet (CLAUDE.md).")
        return 1
    print("Cliquets respectés.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
