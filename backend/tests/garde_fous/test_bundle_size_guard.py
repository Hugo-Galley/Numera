"""Budget de bundle (scripts/quality/check_bundle_size.py) : un chunk gzip au-delà de son budget fait échouer le build."""
import importlib.util
import json
import os
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).parents[3]

_spec = importlib.util.spec_from_file_location("check_bundle_size", REPO_ROOT / "scripts/quality/check_bundle_size.py")
cb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cb)

BUDGET = {"index": 2, "vendor-charts": 2, "_chunk_max": 1, "_total_js": 4, "_total_css": 1}


def _dist(tmp_path: Path, files: dict[str, int]) -> Path:
    """Un faux `dist/assets` : contenu aléatoire, donc presque incompressible (taille gzip ≈ taille brute)."""
    assets = tmp_path / "assets"
    assets.mkdir()
    for name, kb in files.items():
        (assets / name).write_bytes(os.urandom(kb * 1024 - 64))
    return tmp_path


def test_chunk_name_drops_hash():
    assert cb.chunk_name("vendor-charts-xH5qlLeF.js") == "vendor-charts"
    assert cb.chunk_name("index-7YY3Nn23.js") == "index"
    assert cb.chunk_name("useTranslation-Dn2kBZxx.js") == "useTranslation"


def test_within_budget_passes(tmp_path):
    dist = _dist(tmp_path, {"index-aaaaaaaa.js": 1, "vendor-charts-bbbbbbbb.js": 1, "Page-cccccccc.js": 1, "index-dddddddd.css": 1})
    assert cb.check(dist, BUDGET) == []


def test_named_chunk_over_budget_fails(tmp_path):
    dist = _dist(tmp_path, {"index-aaaaaaaa.js": 3})
    assert any("index" in p for p in cb.check(dist, BUDGET))


def test_lazy_chunk_and_totals_over_budget_fail(tmp_path):
    dist = _dist(tmp_path, {"Page-aaaaaaaa.js": 2, "Other-bbbbbbbb.js": 2, "Third-cccccccc.js": 1, "index-dddddddd.css": 2})
    problems = cb.check(dist, BUDGET)
    assert any("Page" in p for p in problems)
    assert any("_total_js" in p for p in problems)
    assert any("_total_css" in p for p in problems)


def test_missing_dist_fails(tmp_path):
    with pytest.raises(SystemExit):
        cb.check(tmp_path / "absent", BUDGET)


def test_budget_file_covers_entry_and_vendor_chunks():
    budget = json.loads((REPO_ROOT / "scripts/quality/baselines/bundle_size_budget.json").read_text())
    assert {"index", "vendor-charts", "vendor-react", "_chunk_max", "_total_js", "_total_css"} <= budget.keys()
