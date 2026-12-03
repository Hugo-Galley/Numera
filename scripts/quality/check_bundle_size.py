#!/usr/bin/env python3
"""Budget de bundle : taille gzip (-9) des fichiers de `frontend/dist/assets`, à lancer après `vite build`.

Budgets en kB (1 024 octets) dans `baselines/bundle_size_budget.json`, à cliquet (check_ratchets.py refuse de les relever) :
- une clé nommée (`index`, `vendor-charts`, …) borne le chunk de ce nom (nom du fichier sans le hash) ;
- `_chunk_max` borne chaque autre chunk JS (pages chargées à la demande) ;
- `_total_js` et `_total_css` bornent la somme.
Dépasser un budget se corrige dans le code (import dynamique, dépendance plus légère), jamais en relevant le budget.

    python3 scripts/quality/check_bundle_size.py            # contrôle de frontend/dist (code 1 si dépassement)
    python3 scripts/quality/check_bundle_size.py --report   # affiche aussi la marge de chaque budget
"""
import argparse
import gzip
import json
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
BUDGET_PATH = Path(__file__).resolve().parent / "baselines" / "bundle_size_budget.json"
DIST = REPO_ROOT / "frontend" / "dist"
HASHED = re.compile(r"^(?P<name>.+)-[A-Za-z0-9_-]{8}\.(js|css)$")


def chunk_name(filename: str) -> str:
    match = HASHED.match(filename)
    return match["name"] if match else filename.rsplit(".", 1)[0]


def gzip_kb(path: Path) -> float:
    return len(gzip.compress(path.read_bytes(), compresslevel=9)) / 1024


def measure(dist: Path) -> tuple[dict[str, float], float, float]:
    """(taille gzip par chunk JS, total JS, total CSS), en kB."""
    assets = dist / "assets"
    if not assets.is_dir():
        sys.exit(f"{assets} introuvable : lancer `npm run build` dans frontend/ avant ce contrôle")
    chunks: dict[str, float] = {}
    total_css = 0.0
    for file in sorted(assets.iterdir()):
        if file.suffix == ".js":
            name = chunk_name(file.name)
            chunks[name] = chunks.get(name, 0.0) + gzip_kb(file)
        elif file.suffix == ".css":
            total_css += gzip_kb(file)
    return chunks, sum(chunks.values()), total_css


def check(dist: Path, budget: dict[str, float], report: bool = False) -> list[str]:
    chunks, total_js, total_css = measure(dist)
    measured = [(name, size, budget.get(name, budget["_chunk_max"])) for name, size in chunks.items()]
    measured += [("_total_js", total_js, budget["_total_js"]), ("_total_css", total_css, budget["_total_css"])]
    if report:
        for name, size, limit in sorted(measured, key=lambda m: m[1] - m[2], reverse=True)[:12]:
            print(f"  {name:<28} {size:8.1f} kB / {limit:g} kB")
    return [f"{name} : {size:.1f} kB gzip, budget {limit:g} kB" for name, size, limit in measured if size > limit]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dist", type=Path, default=DIST)
    parser.add_argument("--report", action="store_true")
    args = parser.parse_args()
    problems = check(args.dist, json.loads(BUDGET_PATH.read_text()), report=args.report)
    if problems:
        print("Budget de bundle dépassé (scripts/quality/baselines/bundle_size_budget.json) :")
        print("\n".join(f"  - {p}" for p in problems))
        print("Alléger le chunk (import dynamique, dépendance plus légère) ; ne jamais relever le budget.")
        return 1
    print("Budget de bundle respecté.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
