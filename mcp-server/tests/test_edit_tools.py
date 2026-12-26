"""Outils d'écriture : visibles seulement pour un token autorisé, une route `/agent-edits/` chacun, effet rendu en clair."""
import asyncio
import json
import os

os.environ.setdefault("MCP_TRANSPORT", "streamable-http")
os.environ.setdefault("MCP_API_URL", "http://backend:8001")

import httpx
import pytest

RESULT = {
    "id": 12, "dry_run": False, "summary": "« CARREFOUR » corrigée", "touched_transactions": 1, "touched_rows": 1,
    "changes": [{"entity": "transactions", "row_id": 7, "label": "CARREFOUR", "date": "2026-11-05T00:00:00", "currency": "EUR",
                 "created": False, "fields": [{"field": "category_id", "before": None, "after": "Courses"}]}],
}


@pytest.fixture()
def backend(monkeypatch):
    from numera_mcp import api_client

    seen: list[tuple[str, str, dict, dict]] = []

    def serve(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content) if request.content else {}
        seen.append((request.method, request.url.path, dict(request.url.params), body))
        return httpx.Response(200, json=RESULT)

    monkeypatch.setattr(api_client.api, "_client", httpx.Client(transport=httpx.MockTransport(serve)))
    monkeypatch.setattr(api_client.api, "_static_token", "nmr_test")
    return seen


def test_each_tool_calls_its_own_route(backend):
    from numera_mcp.tools import edits

    calls = [
        (lambda: edits.update_transaction(7, amount=12.5, category_id=3), "PATCH", "/transactions/7", {"amount": 12.5, "category_id": 3}),
        (lambda: edits.update_transactions([1, 2], tag_ids=[4]), "PATCH", "/transactions", {"ids": [1, 2], "tag_ids": [4]}),
        (lambda: edits.create_category("Animaux", "depense"), "POST", "/categories", {"name": "Animaux", "type": "depense"}),
        (lambda: edits.update_category(3, name="Chats"), "PATCH", "/categories/3", {"name": "Chats"}),
        (lambda: edits.create_tag("Perso", color="#112233"), "POST", "/tags", {"name": "Perso", "color": "#112233"}),
        (lambda: edits.update_tag(4, archived=True), "PATCH", "/tags/4", {"archived": True}),
        (lambda: edits.create_merchant("Zara", labels=["ZARA PARIS"]), "POST", "/merchants", {"name": "Zara", "aliases": ["ZARA PARIS"]}),
        (lambda: edits.update_merchant(5, category_id=3), "PATCH", "/merchants/5", {"category_id": 3}),
        (lambda: edits.add_merchant_label(5, "ZARA LYON"), "POST", "/merchants/5/aliases", {"label": "ZARA LYON"}),
        (lambda: edits.create_categorization_rule("zara", category_id=3), "POST", "/categorization-rules", {"pattern": "zara", "category_id": 3}),
        (lambda: edits.update_categorization_rule(6, priority=2), "PATCH", "/categorization-rules/6", {"priority": 2}),
        (lambda: edits.apply_categorization_rules(), "POST", "/categorization-rules/apply", {}),
    ]
    assert len(calls) == len(edits.WRITE_TOOLS)
    for call, method, path, body in calls:
        call()
        assert backend.pop() == (method, f"/agent-edits{path}", {"dry_run": "false"}, body)


def test_clearing_a_field_is_explicit(backend):
    from numera_mcp.tools import edits

    edits.update_transaction(7, clear_fields=["category_id", "note"], tag_ids=[])
    assert backend.pop()[3] == {"category_id": None, "note": None, "tag_ids": []}


def test_answer_gives_before_after_and_journal_number(backend):
    from numera_mcp.tools import edits

    text = edits.update_transaction(7, category_id=3)
    assert "n° 12" in text
    assert "CARREFOUR" in text
    assert "category_id : aucun → Courses" in text


def test_dry_run_says_nothing_was_written(backend, monkeypatch):
    from numera_mcp.tools import edits

    monkeypatch.setitem(RESULT, "id", None)
    monkeypatch.setitem(RESULT, "dry_run", True)
    text = edits.add_merchant_label(5, "ZARA", dry_run=True)
    assert backend.pop()[2] == {"dry_run": "true"}
    assert "Simulation" in text
    assert "rien n'a été modifié" in text


def test_write_tools_are_hidden_and_refused_without_the_right():
    from numera_mcp import app
    from numera_mcp.auth import current_can_write
    from numera_mcp.tools import edits

    names = {tool.__name__ for tool in edits.WRITE_TOOLS}

    async def visible(allowed: bool) -> dict:
        token = current_can_write.set(allowed)
        try:
            return {t.name: t for t in await app.mcp.list_tools()}
        finally:
            current_can_write.reset(token)

    assert not names & set(asyncio.run(visible(False)))
    tools = asyncio.run(visible(True))
    assert names <= set(tools)
    for name in names:
        assert tools[name].annotations.read_only_hint is False
        assert "seulement si l'utilisateur le demande" in tools[name].description
    with pytest.raises(Exception, match="lecture seule"):
        asyncio.run(app.mcp.call_tool("create_tag", {"name": "x"}))


@pytest.mark.parametrize("allowed", [True, False])
def test_http_client_sees_write_tools_only_with_a_writable_token(monkeypatch, allowed):
    from starlette.testclient import TestClient

    from numera_mcp import app, auth, config

    if config.TRANSPORT != "streamable-http":
        pytest.skip("transport HTTP seulement")
    transport = httpx.MockTransport(lambda _r: httpx.Response(200, json={"auth": "mcp_token", "can_write": allowed}))
    original = httpx.AsyncClient
    monkeypatch.setattr(auth.httpx, "AsyncClient", lambda **kw: original(transport=transport, **kw))
    headers = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json", "Authorization": "Bearer nmr_" + "a" * 43}
    with TestClient(auth.protect(app.http_app(), config.API_BASE_URL)) as client:
        for _ in range(2):  # le second passage lit la validation en cache
            response = client.post("/mcp", headers=headers, json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})
            assert "list_accounts" in response.text
            assert ("update_transaction" in response.text) is allowed
