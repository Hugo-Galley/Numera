"""Contrat commun aux 59 outils de lecture : lecture seule, erreur d'API rendue en texte, API injoignable sans exception.

Chaque outil est appelé avec des arguments minimaux tirés de sa signature, contre un backend simulé.
"""
import inspect
import os

os.environ.setdefault("MCP_API_TOKEN", "nmr_test")

import httpx
import pytest


def _tools():
    from numera_mcp.tools import analytics, budget, budget_revue, classement, comptes, diversite, etf, investissement, projections

    return [tool for module in (budget, budget_revue, comptes, investissement, etf, diversite, analytics, projections, classement)
            for tool in module.TOOLS]


def _required_args(tool) -> dict:
    """Une valeur plausible pour chaque argument obligatoire (les facultatifs gardent leur défaut)."""
    values = {int: 1, str: "x", float: 1.0}
    args = {}
    for name, param in inspect.signature(tool).parameters.items():
        if param.default is inspect.Parameter.empty:
            args[name] = values[param.annotation]
    return args


TOOLS = _tools()
IDS = [tool.__name__ for tool in TOOLS]


class FakeBackend:
    """Backend simulé : `respond` fixe la réponse, `seen` liste les méthodes HTTP reçues."""

    def __init__(self):
        self.seen: list[str] = []
        self.respond = lambda request: httpx.Response(200, json={})

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.seen.append(request.method)
        return self.respond(request)


@pytest.fixture()
def backend(monkeypatch):
    from numera_mcp import api_client

    fake = FakeBackend()
    monkeypatch.setattr(api_client.api, "_client", httpx.Client(transport=httpx.MockTransport(fake)))
    monkeypatch.setattr(api_client.api, "_static_token", "nmr_test")
    return fake


def test_all_tools_are_covered():
    assert len(TOOLS) == 59
    assert len(set(IDS)) == len(IDS)


@pytest.mark.parametrize("tool", TOOLS, ids=IDS)
def test_api_error_is_returned_as_text_with_its_detail(backend, tool):
    backend.respond = lambda request: httpx.Response(503, json={"detail": "Service en maintenance"})

    text = tool(**_required_args(tool))

    assert isinstance(text, str)
    assert text.startswith("❌")
    assert "Service en maintenance" in text


@pytest.mark.parametrize("tool", TOOLS, ids=IDS)
def test_unreachable_api_is_reported_without_raising(backend, tool):
    def refuse(request):
        raise httpx.ConnectError("refused", request=request)

    backend.respond = refuse

    text = tool(**_required_args(tool))

    assert text.startswith("❌")
    assert "MCP_API_URL" in text


@pytest.mark.parametrize("tool", TOOLS, ids=IDS)
def test_tools_only_send_get_requests(backend, tool):
    tool(**_required_args(tool))

    assert backend.seen, "l'outil n'a pas interrogé l'API"
    assert set(backend.seen) == {"GET"}
