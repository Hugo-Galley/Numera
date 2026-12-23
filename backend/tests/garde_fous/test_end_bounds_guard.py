"""Règle 12 : `end` d'une période et `end_of_today()` sont des bornes exclusives, lues avec `<`.

Une comparaison `date <= end` / `<= at` / `<= end_of_today()` inclut le premier instant de la période
suivante (ou les saisies de demain) ; `end >= date` et `date.between(…, end)` aussi, tout comme passer une borne
exclusive (`end`, `end_date`, `end_of_today()`) au paramètre inclusif `until=` d'une requête. Les exceptions légitimes (borne **inclusive** fournie par
l'utilisateur ou date sans heure) se déclarent dans `ALLOWED`, par fonction, avec leur motif.
"""
import ast
import re
from pathlib import Path

APP = Path(__file__).parents[2] / "app"
LAYERS = ("repositories", "services", "domain")

# Colonne ou variable de date comparée en `<=` à une borne de fin.
INCLUSIVE_END = re.compile(r"(\bdate|date_val|\bat)\s*<=\s*(end\w*|at\b|until|end_of_today\(\))")
# Mêmes erreurs, écrites autrement : borne à gauche, `between` (inclusif des deux côtés), ou borne exclusive
# transmise à une requête qui lit `until` en inclusif (la requête seule paraît légitime, c'est l'appel qui est faux)
DISGUISED_INCLUSIVE_END = (
    re.compile(r"\b(end\w*|until|end_of_today\(\))\s*>=\s*[\w.]*\bdate\b"),
    re.compile(r"\bdate\.between\("),
    re.compile(r"\buntil\s*=\s*end\w*\b"),
)

# (fichier, fonction) -> motif de l'exception : une exemption ne couvre que sa fonction, jamais tout le fichier
ALLOWED: dict[tuple[str, str], str] = {
    ("repositories/comptes/financial_events.py", "list_between"): "bornes incluses choisies par l'utilisateur (dates sans heure)",
    ("repositories/analytics/metrics.py", "average_expense"): "date de fin saisie par l'utilisateur, incluse",
    ("domain/loans.py", "remaining_principal"): "échéances de prêt : dates sans heure, `at` est un jour inclus",
    ("repositories/investissement/investment_transactions.py", "trades"): "`until` = date de l'inventaire, incluse (estimation des PRU)",
    ("repositories/investissement/portfolio.py", "latest_snapshot_until"): "relevé à ± 7 jours du Point Zéro, dernier jour inclus",
}


def inclusive_end_comparisons(text: str) -> list[str]:
    return [
        f"{number}: {line.strip()}"
        for number, line in enumerate(text.splitlines(), 1)
        if (INCLUSIVE_END.search(line) and not re.search(r"<=\s*\w+\s*<", line))
        or any(pattern.search(line) for pattern in DISGUISED_INCLUSIVE_END)
    ]


def test_detects_an_inclusive_end_bound():
    assert inclusive_end_comparisons("q.filter(Transaction.date <= end)")
    assert inclusive_end_comparisons("q.filter(Transaction.date <= end_of_today())")
    assert inclusive_end_comparisons("[v for d, v in items if date_val <= end]")
    assert not inclusive_end_comparisons("q.filter(Transaction.date < end)")
    assert not inclusive_end_comparisons("if start <= row.first < end:")


def test_detects_a_disguised_inclusive_end_bound():
    assert inclusive_end_comparisons("q.filter(end_date >= Transaction.date)")
    assert inclusive_end_comparisons("q.filter(Transaction.date.between(start, end))")
    assert inclusive_end_comparisons("repo.investment_operations(db, account.id, until=end_date, since=start_date)")
    assert inclusive_end_comparisons("repo.trades(db, account_id, until=end_of_today())")
    assert not inclusive_end_comparisons("repo.investment_operations(db, account.id, before=end_date)")
    assert not inclusive_end_comparisons("tx_repo.trades(db, account_id, until=cutoff)")
    assert not inclusive_end_comparisons("is_current_period = end >= end_of_today()")


def test_an_exception_covers_its_function_only():
    """Une exemption vaut pour une fonction, pas pour le fichier : un `<=` ajouté ailleurs dans le fichier est vu."""
    text = "def allowed(q, end):\n    return q.filter(T.date <= end)\n\n\ndef added(q, end):\n    return q.filter(T.date <= end)\n"
    assert unexpected_comparisons("domain/x.py", text, {("domain/x.py", "allowed"): "motif"}) == [
        "domain/x.py:6 (added): return q.filter(T.date <= end)"]


def _enclosing_functions(text: str) -> list[tuple[int, int, str]]:
    tree = ast.parse(text)
    return [(n.lineno, n.end_lineno or n.lineno, n.name) for n in ast.walk(tree)
            if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)]


def unexpected_comparisons(relative: str, text: str, allowed: dict[tuple[str, str], str]) -> list[str]:
    """`<=` sur une borne de fin, hors des fonctions exemptées : « fichier:ligne (fonction): code »."""
    functions = _enclosing_functions(text)
    found = []
    for hit in inclusive_end_comparisons(text):
        number = int(hit.split(":", 1)[0])
        # La fonction la plus intérieure qui contient la ligne
        names = [name for start, end, name in sorted(functions) if start <= number <= end]
        name = names[-1] if names else "<module>"
        if (relative, name) not in allowed:
            found.append(f"{relative}:{number} ({name}):{hit.split(':', 1)[1]}")
    return found


def test_no_inclusive_end_bound_outside_the_declared_exceptions():
    found = []
    for layer in LAYERS:
        for path in sorted((APP / layer).rglob("*.py")):
            relative = path.relative_to(APP).as_posix()
            found += unexpected_comparisons(relative, path.read_text(), ALLOWED)
    assert not found, "Borne de fin exclusive lue avec `<=` (règle 12) :\n" + "\n".join(found)


def test_every_exception_still_exists():
    """Une exemption dont la fonction n'a plus de `<=` sur une borne de fin est obsolète."""
    stale = []
    for relative, function in ALLOWED:
        path = APP / relative
        if not path.exists():
            stale.append((relative, function))
            continue
        if not any(f"({function})" in hit for hit in unexpected_comparisons(relative, path.read_text(), {})):
            stale.append((relative, function))
    assert not stale, f"Exceptions obsolètes à retirer : {stale}"
