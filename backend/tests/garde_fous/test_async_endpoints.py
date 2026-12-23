"""Aucun endpoint `async def` : même avec un `await`, son SQL synchrone tourne sur la boucle et fige toute l'API.

Une route est un `def` (threadpool) qui appelle un service asynchrone par `run_async` (`core/sync_bridge.py`)."""
import ast
from pathlib import Path

CONTROLLERS = Path(__file__).resolve().parents[2] / "app" / "controllers"


def _awaits_nothing(node: ast.AST) -> bool:
    return isinstance(node, ast.AsyncFunctionDef) and not any(
        isinstance(n, (ast.Await, ast.AsyncFor, ast.AsyncWith)) for n in ast.walk(node)
    )


def test_no_async_endpoint_without_await():
    offenders = [
        f"{path.relative_to(CONTROLLERS)}:{node.lineno} {node.name}"
        for path in sorted(CONTROLLERS.rglob("*.py"))
        for node in ast.walk(ast.parse(path.read_text()))
        if _awaits_nothing(node)
    ]
    assert offenders == [], "async def sans await (utiliser def) : " + ", ".join(offenders)


def test_no_async_endpoint_at_all():
    """Une fonction décorée (`@router.…`) est un endpoint ; un simple lecteur d'`UploadFile` ne l'est pas."""
    offenders = [
        f"{path.relative_to(CONTROLLERS)}:{node.lineno} {node.name}"
        for path in sorted(CONTROLLERS.rglob("*.py"))
        for node in ast.walk(ast.parse(path.read_text()))
        if isinstance(node, ast.AsyncFunctionDef) and node.decorator_list
    ]
    assert offenders == [], "endpoint async def (utiliser def + run_async) : " + ", ".join(offenders)
