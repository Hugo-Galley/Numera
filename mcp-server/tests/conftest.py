"""Fixtures communes. Imports de `numera_mcp` tardifs : `test_http` fixe le transport avant le premier import."""
import httpx
import pytest


@pytest.fixture()
def api_routes(monkeypatch):
    """Backend simulé par table `{chemin: json}` ; renvoie la liste des requêtes reçues `(chemin, paramètres)`.

    Un chemin absent de la table répond 404, comme l'API."""
    from numera_mcp import api_client

    routes: dict[str, object] = {}
    seen: list[tuple[str, dict[str, str]]] = []

    def serve(request: httpx.Request) -> httpx.Response:
        seen.append((request.url.path, dict(request.url.params)))
        if request.url.path not in routes:
            return httpx.Response(404, json={"detail": "Not Found"})
        return httpx.Response(200, json=routes[request.url.path])

    monkeypatch.setattr(api_client.api, "_client", httpx.Client(transport=httpx.MockTransport(serve)))
    monkeypatch.setattr(api_client.api, "_static_token", "nmr_test")

    class Backend:
        def __init__(self):
            self.routes, self.seen = routes, seen

    return Backend()
