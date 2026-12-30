"""Garde-fou : aucun texte français écrit en dur dans ce que renvoient les controllers, services et calculs.

Tout texte affiché passe par `tr()` / `trn()` (`core/i18n.py`, catalogues `core/locales/`). Ce test lit
chaque chaîne littérale de `app/controllers/`, `app/services/`, `app/domain/` et `app/main.py` et refuse
celles qui ressemblent à du français (lettre accentuée, ou mot outil comme « le », « des », « pour »).

Ne sont pas lus : docstrings, appels au logger, arguments de `tr`/`trn`, descriptions OpenAPI
(`description=`, `summary=`, clé `"description"`), et les modules de **vocabulaire de données** listés
dans `DATA_MODULES`. Une valeur enregistrée ou comparée (nom de catégorie par défaut, libellé de
regroupement que le frontend reconnaît, code attendu par le backend) va dans `ALLOWED`, avec son motif.
Ne pas y ajouter un texte destiné à l'affichage : lui donner une clé de catalogue.
"""
import ast
import re
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "app"
SCANNED = [APP / "controllers", APP / "services", APP / "domain", APP / "main.py"]

# Modules entiers de données (vocabulaire enregistré, en-têtes de fichiers, jeu de démo) : jamais traduits
DATA_MODULES = {
    "services/systeme/demo": "jeu de données de démonstration (enregistré en base)",
    "services/systeme/seeds.py": "catégories par défaut (enregistrées en base)",
    "services/systeme/onboarding_presets.py": "jeux de catégories de départ (enregistrées en base)",
    "domain/etf_normalize.py": "vocabulaire des secteurs et pays des compositions (données)",
    "domain/csv_import.py": "alias d'en-têtes et de types des fichiers importés",
    "domain/finance.py": "normalisation des types de transaction saisis",
    "domain/tax_figures.py": "phrases des fiches Service-Public recherchées pour y lire un chiffre, jamais renvoyées",
    "domain/exports.py": "en-têtes du CSV exporté (format relu par l'import)",
}

# (fichier relatif à app/, littéral) → motif
ALLOWED: dict[tuple[str, str], str] = {
    ("domain/diversity.py", "Liquidités et dérivés"): "libellé de regroupement des compositions, reconnu par le frontend",
    ("domain/investments.py", "Non classé"): "libellé de regroupement, comparé par le frontend (chartPalette)",
    ("domain/tax.py", r"\bcto\b|compte titres?"): "motif de reconnaissance d'un nom de compte",
    ("domain/category_roles.py", "Épargne"): "nom de catégorie enregistré",
    ("domain/category_roles.py", "Intérêts"): "nom de catégorie enregistré",
    ("domain/category_roles.py", "Intérêt"): "nom de catégorie enregistré",
    ("services/analytics/investments/allocation.py", "Liquidités"): "classe d'actifs proposée et enregistrée",
    ("services/analytics/investments/allocation.py", "Or & Matières Premières"): "classe d'actifs proposée et enregistrée",
    ("services/analytics/investments/allocation.py", "Santé"): "secteur proposé et enregistré",
    ("services/analytics/investments/allocation.py", "Télécoms"): "secteur proposé et enregistré",
    ("services/analytics/investments/allocation.py", "Marchés Émergents"): "zone proposée et enregistrée",
    ("services/budget/benefit_generation.py", ") : remplacé par le vrai versement à l'import"): "note enregistrée sur la transaction",
    ("services/investissement/etf_composition.py", " : sources en échec ("): "message d'exception journalisé, jamais renvoyé",
    ("main.py", "démo"): "nom d'étape de la tâche de fond (journaux)",
    ("main.py", "récurrences"): "nom d'étape de la tâche de fond (journaux)",
    ("main.py", "récurrences reconnues"): "nom d'étape de la tâche de fond (journaux)",
    ("main.py", "récurrences non reliées"): "nom d'étape de la tâche de fond (journaux)",
    ("domain/expected.py", "pour"): "mot vide ignoré dans le nom d'une récurrence",
    ("main.py", "aides (génération)"): "nom d'étape de la tâche de fond (journaux)",
}

# Mots outils en minuscules (sensible à la casse : un suffixe de place boursière « .DU » n'est pas du français)
FRENCH = re.compile(r"[éèêëàâùûçôîïœÉÈÊÀÇ]|\b(le|la|les|des|du|une|est|pour|vos|votre|aucun|aucune|avec|sans|introuvable)\b")
LOGGER_METHODS = {"debug", "info", "warning", "error", "exception", "critical"}
DOC_KEYWORDS = {"description", "summary", "title", "help"}


def _rel(path: Path) -> str:
    return path.relative_to(APP).as_posix()


def _is_data_module(rel: str) -> bool:
    return any(rel == m or rel.startswith(m.rstrip("/") + "/") for m in DATA_MODULES)


def _ignored_nodes(tree: ast.AST) -> set[int]:
    ignored: set[int] = set()

    def drop(node: ast.AST) -> None:
        ignored.update(id(n) for n in ast.walk(node))

    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if isinstance(body, list) and body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
            ignored.add(id(body[0].value))  # docstring
        if isinstance(node, ast.Call):
            func = node.func
            is_log = isinstance(func, ast.Attribute) and func.attr in LOGGER_METHODS
            is_tr = isinstance(func, ast.Name) and func.id in {"tr", "trn"}
            if is_log or is_tr:
                drop(node)
            for kw in node.keywords:
                if kw.arg in DOC_KEYWORDS:
                    drop(kw)
        if isinstance(node, ast.Dict):
            for k, v in zip(node.keys, node.values, strict=True):
                if isinstance(k, ast.Constant) and k.value in DOC_KEYWORDS:
                    drop(v)
    return ignored


def _french_literals() -> list[tuple[str, int, str]]:
    found = []
    files = [p for s in SCANNED for p in ([s] if s.is_file() else sorted(s.rglob("*.py")))]
    for path in files:
        rel = _rel(path)
        if _is_data_module(rel):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        ignored = _ignored_nodes(tree)
        found.extend(
            (rel, node.lineno, node.value) for node in ast.walk(tree)
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in ignored
            and FRENCH.search(node.value) and (rel, node.value) not in ALLOWED
        )
    return found


def test_no_hardcoded_french_text_returned_by_the_api():
    found = _french_literals()
    assert not found, "Texte français en dur (passer par tr(), cf. backend/CLAUDE.md § Langue des textes) :\n" + "\n".join(
        f"  app/{rel}:{line}: {text!r}" for rel, line, text in found
    )


def test_allowed_entries_still_exist():
    # Une exception devenue inutile disparaît de la liste (cliquet)
    sources = {rel: (APP / rel).read_text(encoding="utf-8") for rel, _ in ALLOWED}
    stale = [(rel, text) for rel, text in ALLOWED if repr(text)[1:-1] not in sources[rel] and text not in sources[rel]]
    assert not stale, f"Entrées d'ALLOWED sans effet : {stale}"


def test_guard_catches_a_french_literal():
    # Le détecteur voit une phrase française renvoyée, et ignore docstring, journal et argument de tr()
    tree = ast.parse('def f():\n    """Docstring en français."""\n    logger.info("Écrit")\n    tr("clé")\n'
                     '    return "Compte introuvable"\n')
    ignored = _ignored_nodes(tree)
    hits = [n.value for n in ast.walk(tree)
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in ignored and FRENCH.search(n.value)]
    assert hits == ["Compte introuvable"]
