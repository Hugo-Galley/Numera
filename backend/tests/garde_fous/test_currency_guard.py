"""Conversion en EUR : une seule définition, `domain/currency.py` (`to_eur`, `eur_or_none`, `sum_eur`, `convert`).

Interdit ailleurs dans `app/` : diviser ou multiplier par un taux lu dans un dictionnaire de taux
(`x / rates.get(devise, 1.0)`, `rate = rates.get(…)` puis `x / rate`), et redéfinir une fonction `to_eur`.
Un taux daté passe par `services/comptes/exchange_rates.py::convert_amount` (ou `FxBook`)."""
import re
from pathlib import Path

APP = Path(__file__).parents[2] / "app"
SOURCE = "domain/currency.py"
# Fichiers qui manipulent les taux eux-mêmes (stockage, conversion datée), pas des montants à convertir
ALLOWED = {
    "services/comptes/exchange_rates.py": "conversion datée par taux croisé (convert_amount)",
}

RATE_LOOKUP = re.compile(r"\b\w*rates\s*(\.get\(|\[)")
RATE_ARITHMETIC = re.compile(r"[/*]\s*\(?\s*\w*rates\s*(\.get\(|\[)|\b\w*rates\s*(\.get\([^)]*\)|\[[^]]*\])\s*[/*]")
RATE_VARIABLE = re.compile(r"^\s*(\w+)\s*=\s*\w*rates\s*(\.get\(|\[)")
LOCAL_TO_EUR = re.compile(r"^\s*(async\s+)?def\s+_?to_eur\b")


def _violations(path: Path) -> list[str]:
    found = []
    lines = path.read_text().splitlines()
    rate_vars: set[str] = set()
    for number, line in enumerate(lines, 1):
        code = line.split("#", 1)[0]
        match = RATE_VARIABLE.match(code)
        if match:
            rate_vars.add(match.group(1))
        uses_rate_var = any(re.search(rf"[/*]\s*{var}\b", code) for var in rate_vars)
        if RATE_ARITHMETIC.search(code) or uses_rate_var or LOCAL_TO_EUR.match(code):
            found.append(f"{number}: {line.strip()}")
    return found


def test_conversion_eur_jamais_reecrite_a_la_main():
    offenders = []
    for path in sorted(APP.rglob("*.py")):
        rel = path.relative_to(APP).as_posix()
        if rel == SOURCE or rel in ALLOWED or rel.startswith("integrations/"):
            continue
        offenders += [f"{rel}:{v}" for v in _violations(path)]
    assert not offenders, "Conversion EUR écrite à la main : passer par app.domain.currency\n" + "\n".join(offenders)


def test_garde_fou_detecte_les_formes_connues(tmp_path):
    sample = tmp_path / "x.py"
    sample.write_text(
        "a = total / rates.get(cur, 1.0)\n"
        "rate = fx_rates.get(acc.currency, 1.0) or 1.0\n"
        "b = value / rate\n"
        "def to_eur(v):\n    pass\n"
        "c = to_eur(1.0, 'USD', rates)\n"
    )
    assert [v.split(":")[0] for v in _violations(sample)] == ["1", "3", "4"]
