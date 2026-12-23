"""Compte détenu pour un tiers (`accounts.held_for`) : toute requête globale des flux applique `own_account()`.

Une fonction qui interroge transactions, opérations, récurrences ou comptes doit soit viser un compte précis (paramètre
obligatoire `account_id`, ou liste d'ids déjà filtrée), soit appliquer `own_account()`, directement ou par une fonction du
même fichier. Les exceptions légitimes se déclarent dans `ALLOWED`, par fonction, avec leur motif.
Le comportement est vérifié route par route par `tests/comptes/test_third_party_flows.py`."""
import ast
from pathlib import Path

REPOSITORIES = Path(__file__).parents[2] / "app" / "repositories"

# Hors de ce garde-fou : contrôle des données (chaque compte doit être propre) et placements (comptes choisis par le service)
NOT_CHECKED = {"analytics/audit.py", "analytics/investments.py", "analytics/diversity.py"}
CHECKED = [
    *sorted({p.relative_to(REPOSITORIES).as_posix() for p in (REPOSITORIES / "analytics").glob("*.py")} - NOT_CHECKED),
    "budget/month_review.py",
    "budget/subscription_prices.py",
]

MODELS = {"Transaction", "InvestmentTransaction", "RecurringTransaction", "Account"}
SCOPED_PARAMETERS = {"account_id", "account_ids", "recurring_id", "recurring_ids", "ids"}

ALLOWED: dict[tuple[str, str], str] = {
    ("analytics/budget.py", "_net_by_currency"): "base de requête : chaque fonction appelante filtre (vérifié ici)",
    ("analytics/common.py", "income_criterion"): "critère SQL : la requête appelante filtre",
    ("analytics/common.py", "own_investment_amount"): "expression SQL : la requête appelante filtre",
    ("analytics/common.py", "category_lines"): "sous-requête jointe sur `transaction_id` : la requête appelante filtre",
    ("analytics/common.py", "budget_versement_ids"): "sous-requête d'ids : la requête appelante filtre",
    ("analytics/common.py", "ticket_restaurant_account_ids"): "liste d'exclusion : un compte de plus n'ajoute rien",
    ("analytics/metrics.py", "account_currencies"): "devises à charger, aucun montant",
    ("analytics/metrics.py", "all_accounts"): "référentiel du calendrier, qui écarte lui-même les comptes de tiers",
    ("analytics/subscriptions.py", "ignore_detection"): "écriture : marque un marchand et un montant",
}


def _names(node: ast.AST) -> set[str]:
    return {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}


def _required_parameters(function: ast.FunctionDef) -> set[str]:
    """Paramètres non optionnels (`account_id: int | None` vaut aussi pour la vue globale)."""
    return {a.arg for a in function.args.args if a.annotation is None or "None" not in ast.unparse(a.annotation)}


def _reads_accounts(function: ast.FunctionDef) -> bool:
    """La fonction construit une requête (`db.query(...)`, `select(...)`) sur un des modèles surveillés."""
    for call in (n for n in ast.walk(function) if isinstance(n, ast.Call)):
        target = call.func
        is_query = (isinstance(target, ast.Attribute) and target.attr == "query") or (
            isinstance(target, ast.Name) and target.id == "select")
        if is_query and _names(function) & MODELS:
            return True
    return False


def unfiltered_functions(source: str) -> list[str]:
    """Fonctions qui interrogent les comptes de tout le monde sans `own_account()`."""
    functions = {n.name: n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef)}
    filtering = {"own_account"}
    while added := {name for name, f in functions.items() if name not in filtering and _names(f) & filtering}:
        filtering |= added
    # Une base de requête partagée (`_net_by_currency`) ne filtre pas : ses appelantes doivent le faire
    reading = {name for name, f in functions.items() if _reads_accounts(f)}
    while added := {name for name, f in functions.items() if name not in reading and _names(f) & (reading - filtering)}:
        reading |= added
    return [name for name, f in functions.items()
            if name in reading and name not in filtering and not _required_parameters(f) & SCOPED_PARAMETERS]


def test_detects_a_global_query_without_the_filter():
    query = "    return db.query(Transaction).filter(Transaction.type == 'Sortie').all()\n"
    assert unfiltered_functions(f"def total(db):\n{query}") == ["total"]
    assert unfiltered_functions(f"def total(db, account_id: int | None):\n{query}") == ["total"]
    assert unfiltered_functions(f"def total(db, account_id: int):\n{query}") == []
    assert unfiltered_functions("def total(db):\n    return db.query(Transaction).filter(own_account()).all()\n") == []
    assert unfiltered_functions(
        "def _scope(q):\n    return q.filter(own_account())\n\ndef total(db):\n    return _scope(db.query(Transaction)).all()\n") == []
    assert unfiltered_functions(
        "def _base(db):\n    return db.query(Transaction)\n\ndef total(db):\n    return _base(db).all()\n") == ["_base", "total"]
    assert unfiltered_functions("def categories(db):\n    return db.query(Category).all()\n") == []


def test_every_global_query_excludes_third_party_accounts():
    found = [f"{file}::{name}" for file in CHECKED for name in unfiltered_functions((REPOSITORIES / file).read_text())
             if (file, name) not in ALLOWED]
    assert not found, "Requête globale sans `own_account()` (compte de tiers compté dans mes totaux) :\n" + "\n".join(found)


def test_every_exception_is_still_needed():
    stale = [key for key in ALLOWED if key[1] not in unfiltered_functions((REPOSITORIES / key[0]).read_text())]
    assert not stale, f"Exceptions obsolètes à retirer : {stale}"
