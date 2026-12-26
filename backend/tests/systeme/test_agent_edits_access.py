"""Droit d'écriture d'un jeton MCP : refusé par défaut, limité à `/agent-edits/`."""
import re

from app.main import app
from app.models.agent_edit import AgentEdit
from app.models.category import Category
from app.models.mcp_token import McpToken
from tests.systeme.agent_edits_support import make_token

NEW_CATEGORY = {"name": "Animaux", "type": "depense"}


def test_token_is_read_only_unless_asked(client, db_session):
    response = client.post("/admin/mcp-tokens", json={"name": "Claude", "current_password": "admin"})
    assert response.json()["can_write"] is False
    assert db_session.query(McpToken).one().can_write is False


def test_read_only_token_cannot_edit(client, fresh_db):
    headers = make_token(client, can_write=False)
    assert client.post("/agent-edits/categories", json=NEW_CATEGORY, headers=headers).status_code == 403
    assert client.get("/auth/whoami", headers=headers).json()["can_write"] is False
    with fresh_db() as s:
        assert s.query(Category).count() == 0


def test_writable_token_edits_and_says_so(client, fresh_db):
    headers = make_token(client)
    assert client.get("/auth/whoami", headers=headers).json()["can_write"] is True
    assert client.post("/agent-edits/categories", json=NEW_CATEGORY, headers=headers).status_code == 200
    with fresh_db() as s:
        assert s.query(Category).one().name == "Animaux"


def test_writable_token_is_refused_on_every_other_writing_route(client):
    headers = make_token(client)
    accepted, tried = [], 0
    for path, item in app.openapi()["paths"].items():
        for method in {"post", "put", "patch", "delete"} & set(item):
            if path.startswith("/agent-edits/") or path in ("/auth/token", "/auth/totp/login") or path.startswith("/auth/passkey/login/"):
                continue
            tried += 1
            status = client.request(method.upper(), re.sub(r"\{[^}]+\}", "1", path), headers=headers).status_code
            if status != 403:
                accepted.append(f"{method} {path} -> {status}")
    assert tried > 80
    assert accepted == []


def test_writable_token_reads_neither_admin_nor_exports(client):
    headers = make_token(client)
    for path in ("/admin/profile", "/admin/agent-edits", "/export/transactions.csv"):
        assert client.get(path, headers=headers).status_code == 403


def test_interface_session_cannot_use_agent_routes(client, fresh_db):
    token = client.post("/auth/token", data={"username": "admin", "password": "admin"}).json()["access_token"]
    make_token(client)
    response = client.post("/agent-edits/categories", json=NEW_CATEGORY, headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 403
    with fresh_db() as s:
        assert s.query(AgentEdit).count() == 0


def test_writable_token_always_expires_within_90_days(client):
    for days in (None, 365):
        body = {"name": "x", "current_password": "admin", "can_write": True, "expires_in_days": days}
        assert client.post("/admin/mcp-tokens", json=body).status_code == 422


def test_revoked_or_disabled_access_stops_writing(client):
    headers = make_token(client)
    from tests.systeme.agent_edits_support import as_owner

    as_owner()
    assert client.put("/admin/profile", json={"mcp_enabled": False}).status_code == 200
    from app.controllers.deps import get_current_user

    app.dependency_overrides.pop(get_current_user)
    assert client.post("/agent-edits/categories", json=NEW_CATEGORY, headers=headers).status_code == 401
