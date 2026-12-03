"""Chaque route de l'API exige un jeton, sauf la liste explicite des routes publiques ci-dessous.

La protection repose sur la liste manuelle `protected_routers` de `app/main.py` (et, pour les routes de gestion
sous `/auth`, sur un `Depends(get_current_user)` posé route par route) : un router oublié serait public sans
qu'aucun autre test ne le voie. Ce garde-fou appelle chaque route sans jeton, avec la vraie dépendance
d'authentification (pas d'override de `get_current_user`), et attend un 401.
"""
import re

import pytest
from fastapi.testclient import TestClient

from app.controllers.deps import get_current_user
from app.main import app

# Routes publiques, chacune pour une raison précise. Toute autre route doit renvoyer 401 sans jeton.
PUBLIC_ROUTES = {
    ("GET", "/health"),  # sonde du conteneur et de Nginx, avant toute connexion
    ("POST", "/auth/token"),  # connexion par mot de passe
    ("POST", "/auth/totp/login"),  # second facteur de la connexion
    ("GET", "/auth/passkey/available"),  # l'écran de connexion propose la passkey s'il en existe une
    ("POST", "/auth/passkey/login/options"),  # connexion par passkey
    ("POST", "/auth/passkey/login/verify"),
    ("GET", "/logos/img/{ref}"),  # une balise <img> n'envoie pas le JWT ; référence validée, lecture seule
}


def _api_routes() -> list[tuple[str, str]]:
    """Toutes les routes déclarées (le schéma OpenAPI les liste toutes : aucune n'est `include_in_schema=False`)."""
    return sorted((method.upper(), path) for path, item in app.openapi()["paths"].items() for method in item)


def _concrete(path: str) -> str:
    """Remplace chaque paramètre de chemin par une valeur plausible : la validation passe après l'auth, mais un
    paramètre entier mal formé ne doit pas masquer l'absence de 401."""
    return re.sub(r"\{[^}]+\}", "1", path)


@pytest.fixture()
def anonymous_client(client: TestClient):
    """Le client de test, mais avec la vraie dépendance d'authentification (comme `real_auth_client`)."""
    app.dependency_overrides.pop(get_current_user, None)
    yield client


def test_public_routes_list_matches_existing_routes():
    """Une route publique renommée ou supprimée doit sortir de la liste, sinon la liste ment."""
    existing = set(_api_routes())
    assert PUBLIC_ROUTES.issubset(existing), sorted(PUBLIC_ROUTES - existing)


def test_every_route_without_token_is_rejected(anonymous_client: TestClient):
    """Un seul client pour toutes les routes (un client par route coûterait une minute à la suite)."""
    protected = [route for route in _api_routes() if route not in PUBLIC_ROUTES]
    accepted = []
    for method, path in protected:
        status = anonymous_client.request(method, _concrete(path)).status_code
        if status != 401:
            accepted.append(f"{method} {path} -> {status}")

    assert len(protected) > 150  # la découverte des routes fonctionne
    assert accepted == [], "routes accessibles sans jeton (à protéger ou à ajouter à PUBLIC_ROUTES avec un motif)"
