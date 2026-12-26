"""Aucun calcul ne dépend du nom d'une catégorie : seul `domain/category_roles.py` compare un nom à un texte.

Une catégorie se reconnaît à son `role`. Est refusé ailleurs dans `app/` : comparer `Category.name`, `category.name`,
`cat_name`… à un texte écrit en dur, directement, dans une liste, ou par une constante du même fichier ou importée."""
import ast
from pathlib import Path

APP = Path(__file__).parents[2] / "app"
SOURCE = "domain/category_roles.py"
# Jeu de démo : il construit et renomme ses propres catégories, sans rien calculer
ALLOWED = {"services/systeme/demo/generator.py"}
SQL_COMPARISONS = {"in_", "notin_", "not_in", "is_distinct_from", "like", "ilike", "notlike", "notilike", "startswith",
                   "istartswith", "endswith", "contains", "icontains", "casefold"}
NAME_VARIABLES = {"cat_name", "category_name"}


def _is_category_name(node: ast.AST) -> bool:
    """`Category.name`, `tx.category.name`, `cat.name`, `row.cat_name`, `item["category"]["name"]`, ou l'un d'eux dans un appel."""
    if isinstance(node, ast.Name):
        return node.id in NAME_VARIABLES
    if isinstance(node, ast.Attribute):
        if node.attr in NAME_VARIABLES:
            return True
        owner = node.value
        owner_name = owner.id if isinstance(owner, ast.Name) else owner.attr if isinstance(owner, ast.Attribute) else ""
        return node.attr == "name" and owner_name.lower() in {"category", "cat", "categories"}
    if isinstance(node, ast.Subscript):
        key = node.slice.value if isinstance(node.slice, ast.Constant) else None
        return key in NAME_VARIABLES or (key == "name" and "cat" in ast.unparse(node.value).lower())
    if isinstance(node, ast.Call):  # func.lower(Category.name), func.coalesce(Category.name, ""), cat.name.lower()
        inner = [*node.args, *([node.func.value] if isinstance(node.func, ast.Attribute) else [])]
        return any(_is_category_name(arg) for arg in inner)
    return False


def _constants(tree: ast.Module) -> set[str]:
    """Noms du module qui valent un texte ou une collection de textes."""
    return {
        target.id for node in tree.body if isinstance(node, ast.Assign) and _is_text(node.value, set())
        for target in node.targets if isinstance(target, ast.Name)
    }


def _is_text(node: ast.AST, constants: set[str]) -> bool:
    if isinstance(node, ast.Constant):
        return isinstance(node.value, str) and node.value != ""
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        return any(_is_text(item, constants) for item in node.elts)
    if isinstance(node, ast.Call):  # frozenset({...})
        return any(_is_text(arg, constants) for arg in node.args)
    if isinstance(node, ast.Name):
        return node.id in constants
    return isinstance(node, ast.Attribute) and node.attr in constants


def violations(source: str, shared_constants: frozenset[str] = frozenset()) -> list[int]:
    tree = ast.parse(source)
    constants = _constants(tree) | shared_constants
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Compare):
            sides = [node.left, *node.comparators]
            if any(map(_is_category_name, sides)) and any(_is_text(side, constants) for side in sides):
                found.append(node.lineno)
        elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in SQL_COMPARISONS
              and _is_category_name(node.func.value) and any(_is_text(arg, constants) for arg in node.args)):
            found.append(node.lineno)
    return sorted(found)


def test_no_calculation_depends_on_a_category_name():
    sources = {p.relative_to(APP).as_posix(): p.read_text() for p in sorted(APP.rglob("*.py"))}
    shared = frozenset(
        name for source in sources.values() for name in _constants(ast.parse(source)) if "CATEGOR" in name)
    offenders = [f"{path}:{line}" for path, source in sources.items() if path != SOURCE and path not in ALLOWED
                 for line in violations(source, shared)]
    assert not offenders, "Nom de catégorie comparé à un texte en dur : utiliser Category.role\n" + "\n".join(offenders)


def test_guard_sees_the_known_forms():
    sample = (
        'NAMES = ["Epargne"]\n'
        'a = Category.name == "Salaire"\n'
        'b = Category.name.in_(NAMES)\n'
        'c = func.coalesce(Category.name, "").notin_(["Epargne"])\n'
        'd = tx.category.name in ("Investissement", "Epargne")\n'
        'e = func.lower(Category.name) == "salaire"\n'
        'f = Category.name.ilike("Remboursement%")\n'
        'g = item["category"]["name"] not in NAMES\n'
        'h = cat_name == "Epargne"\n'
        'ok = [Category.name == name, category.role == "epargne", Category.name.ilike(pattern), account.name == "PEA"]\n'
    )
    assert violations(sample) == [2, 3, 4, 5, 6, 7, 8, 9]
